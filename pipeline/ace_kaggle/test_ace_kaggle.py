#!/usr/bin/env python3
"""ace_kaggle ke test — bina GPU, bina network, bina quota.
Chalao: python3 -m pytest pipeline/ace_kaggle/test_ace_kaggle.py -q
ya seedha: python3 pipeline/ace_kaggle/test_ace_kaggle.py"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ace_kaggle_generate as kg
import ace_spaces as sp

PAYLOAD = {"style": "s", "lyrics": "[Verse]\nदिल है",
           "vocal_language": "hi", "bpm": 84, "duration": 30,
           "thinking": True, "seed": 1, "shift": 3.0}


def test_default_jobs_recipe():
    jobs = kg.load_jobs(None)
    assert jobs[0]["bpm"] == 84 and jobs[0]["vocal_language"] == "hi"
    # Input-pipe (28 Dec): default Devanagari frozen recipe hai,
    # Roman Hinglish nahi.
    assert "अभी शौक के लिए लिखता हूँ" in jobs[0]["lyrics"]
    assert jobs[0]["duration"] == 30 and jobs[0]["shift"] == 3.0


def test_example_jobs_file():
    p = os.path.join(os.path.dirname(__file__), "jobs.example.json")
    jobs = kg.load_jobs(p)
    assert [j["id"] for j in jobs] == ["take1", "take2", "take3"]
    assert all("अभी शौक" in j["lyrics"] for j in jobs)


def test_bad_jobs_rejected():
    for bad in ([{"id": "a"}],
                [{"id": "a", "lyrics": "[Verse]\nदिल है",
                  "duration": 5}],
                [{"id": "a", "lyrics": "[Verse]\nदिल है"},
                 {"id": "a", "lyrics": "[Verse]\nमोहब्बत है"}]):
        with tempfile.NamedTemporaryFile("w", suffix=".json",
                                         delete=False) as f:
            json.dump(bad, f)
            path = f.name
        try:
            kg.load_jobs(path)
            raise AssertionError(f"bad jobs pass ho gaye: {bad}")
        except ValueError:
            pass
        finally:
            os.unlink(path)


def test_dry_run_no_network():
    assert kg.main(["--dry-run"]) == 0
    info = kg.check_env()
    assert "ready_for_generation" in info and "platform" in info


def test_space_data_shapes():
    # 14 Dec 2026 live /gradio_api/info jaanch ke param counts
    assert len(sp.space_data("openvoicelabs", PAYLOAD)) == 7
    assert len(sp.space_data("tk-ace-step", PAYLOAD)) == 16
    assert len(sp.space_data("yfc-demo", PAYLOAD)) == 10
    assert sp.space_data("openvoicelabs", PAYLOAD)[3] == "hi"
    assert sp.space_data("tk-ace-step", PAYLOAD)[7] == "hi"
    assert sp.space_data("tk-ace-step", PAYLOAD)[8] == "turbo"  # quota-bachat
    assert sp.FALLBACK_ORDER[-1] == "yfc-demo"  # vocal_language nahi hai


def test_fallback_dry_run_bina_token():
    for k in ("ACE_ENABLED", "HF_TOKEN", "ACE_ANONYMOUS"):
        os.environ.pop(k, None)
    with tempfile.TemporaryDirectory() as d:
        job = sp.submit_with_fallback(PAYLOAD, d)
        assert job["status"] == "dry-run" and job["attempts"] == []
        assert os.path.exists(os.path.join(d, "ace-spaces-job.json"))


def test_notebook_valid_json():
    p = os.path.join(os.path.dirname(__file__), "ace_kaggle.ipynb")
    nb = json.load(open(p, encoding="utf-8"))
    assert nb["nbformat"] == 4 and len(nb["cells"]) >= 5
    src = "\n".join("".join(c.get("source", [])) for c in nb["cells"])
    assert "ace_kaggle_generate" in src and "HF_TOKEN" not in src


def test_no_editable_install_cloned_path():
    # Kaggle Python 3.13 par pip editable install fail hota hai —
    # script aur notebook dono mein "-e" install kabhi wapas na aaye,
    # cloned repo path sys.path se chale.
    here = os.path.dirname(os.path.abspath(__file__))
    src = open(os.path.join(here, "ace_kaggle_generate.py"),
               encoding="utf-8").read()
    assert '"-e", repo_dir' not in src and "'-e'" not in src
    assert "sys.path.insert(0, repo_dir)" in src
    nb = json.load(open(os.path.join(here, "ace_kaggle.ipynb"),
                        encoding="utf-8"))
    nb_src = "\n".join("".join(c.get("source", [])) for c in nb["cells"])
    assert '"-e", repo_dir' not in nb_src
    assert "sys.path.insert(0, repo_dir)" in nb_src
    embedded = next("".join(c.get("source", [])) for c in nb["cells"]
                    if "".join(c.get("source", [])).startswith(
                        "%%writefile ace_kaggle_generate.py\n"))
    assert embedded == "%%writefile ace_kaggle_generate.py\n" + src


def test_complete_model_cache_is_symlinked_without_copy():
    with tempfile.TemporaryDirectory() as td:
        cache = os.path.join(td, "cache")
        checkpoints = os.path.join(cache, "checkpoints")
        repo = os.path.join(td, "repo")
        os.makedirs(repo)
        for model in kg._CACHE_MODELS:
            model_dir = os.path.join(checkpoints, model)
            os.makedirs(model_dir)
            with open(os.path.join(model_dir, "weights.bin"), "wb") as handle:
                handle.write(b"fixture")
        with open(os.path.join(cache, "ace-model-cache.json"), "w",
                  encoding="utf-8") as handle:
            json.dump({"schema_version": 1, "complete": True,
                       "models": list(kg._CACHE_MODELS)}, handle)

        assert kg.prepare_model_cache(repo, cache) is True
        for model in kg._CACHE_MODELS:
            target = os.path.join(repo, "checkpoints", model)
            assert os.path.islink(target)
            assert os.path.realpath(target) == os.path.realpath(
                os.path.join(checkpoints, model))
        assert kg.prepare_model_cache(repo, cache) is True


def test_incomplete_model_cache_fails_before_download():
    with tempfile.TemporaryDirectory() as td:
        repo = os.path.join(td, "repo")
        os.makedirs(repo)
        with open(os.path.join(td, "ace-model-cache.json"), "w",
                  encoding="utf-8") as handle:
            json.dump({"schema_version": 1, "complete": False,
                       "models": list(kg._CACHE_MODELS)}, handle)
        try:
            kg.prepare_model_cache(repo, td)
            raise AssertionError("incomplete cache must fail-fast")
        except RuntimeError as exc:
            assert "fail-fast" in str(exc)


def test_managed_run_refuses_uncached_model_download():
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as repo, \
            patch.object(kg.glob, "glob", return_value=[]), \
            patch.dict(os.environ, {"ACE_REQUIRE_MODEL_CACHE": "true",
                                    "ACE_MODEL_CACHE_DIR": ""}):
        try:
            kg.prepare_model_cache(repo)
            raise AssertionError("managed run must not redownload weights")
        except RuntimeError as exc:
            assert "refusing 9-10GB model download" in str(exc)


def test_xet_disabled_progress_log():
    # Kaggle par HF Xet download atak jata hai; script+notebook dono
    # mein HF_HUB_DISABLE_XET=1 aur progress log pakka rahe.
    here = os.path.dirname(os.path.abspath(__file__))
    src = open(os.path.join(here, "ace_kaggle_generate.py"),
               encoding="utf-8").read()
    assert 'os.environ.setdefault("HF_HUB_DISABLE_XET", "1")' in src
    assert src.index("HF_HUB_DISABLE_XET") < src.index("def generate")
    assert "download progress" in src and "_progress_watch" in src
    nb = json.load(open(os.path.join(here, "ace_kaggle.ipynb"),
                        encoding="utf-8"))
    nb_src = "\n".join("".join(c.get("source", [])) for c in nb["cells"])
    assert "HF_HUB_DISABLE_XET" in nb_src and "download progress" in nb_src
    assert "prepare_model_cache" in nb_src
    assert "ACE_REQUIRE_MODEL_CACHE" in nb_src
    assert os.environ.get("HF_HUB_DISABLE_XET") == "1"


def test_torchaudio_pin_drop_stub():
    # Kaggle Python 3.13 + torch 2.11 par ACE ka torchaudio==2.10
    # pin load fail karta hai — pin hate, stub soundfile se chale.
    lines = ["torch==2.10.0+cu128; sys_platform == 'linux'\n",
             "torchaudio==2.10.0+cu128; sys_platform == 'linux'\n",
             "torchvision==0.25.0+cu128\n", "torchcodec>=0.9.1\n",
             "torchao>=0.16.0,<0.17.0\n",
             "--extra-index-url https://download.pytorch.org/whl/cu128\n",
             "flash-attn; sys_platform == 'linux'\n",
             "soundfile>=0.13.1\n", "transformers>=4.51.0,<4.58.0\n"]
    kept = "".join(kg.clean_requirements(lines))
    for gone in ("torch==", "torchaudio", "torchvision", "torchcodec",
                 "torchao", "flash", "download.pytorch.org"):
        assert gone not in kept, gone
    assert "soundfile" in kept and "transformers" in kept
    assert kg.ensure_torchaudio_stub(force=True) is True
    import torchaudio
    assert torchaudio.__version__ == "stub-soundfile"
    assert callable(torchaudio.load) and callable(torchaudio.save)
    assert callable(torchaudio.functional.resample)
    assert callable(torchaudio.transforms.Resample)
    try:
        import soundfile, torch  # noqa: F401
    except Exception:
        return  # VM par torch/soundfile nahi — roundtrip Kaggle par
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "t.wav")
        torchaudio.save(p, torch.zeros(2, 4800), 48000)
        wav, sr = torchaudio.load(p)
        assert sr == 48000 and wav.shape == (2, 4800)
        assert torchaudio.transforms.Resample(48000, 24000)(wav).shape[-1] \
            == 2400
    here = os.path.dirname(os.path.abspath(__file__))
    nb = json.load(open(os.path.join(here, "ace_kaggle.ipynb"),
                        encoding="utf-8"))
    nb_src = "\n".join("".join(c.get("source", [])) for c in nb["cells"])
    assert "ensure_torchaudio_stub" in nb_src
    assert "clean_requirements" in nb_src


def test_pre_ampere_float32_patch():
    # T4 (cc 7.5) par upstream float16/bfloat16 NaN deta hai —
    # cloned repo float32 ho, Ampere (8.6) par kuch na badle,
    # dobara chalane par idempotent rahe.
    snippets = {
        "acestep/core/generation/handler/init_service_orchestrator.py":
            "                    self.dtype = torch.float16\n"
            '                        "using float16 instead of bfloat16.")\n',
        "acestep/core/generation/handler/memory_utils.py":
            "            if cuda_supports_bfloat16(_cuda_device_index(target_device)):\n"
            "                return torch.bfloat16\n"
            "            return torch.float16\n",
        "acestep/llm_inference.py":
            '                if device in ["cuda", "xpu"]:\n'
            "                    self.dtype = torch.bfloat16\n",
    }
    with tempfile.TemporaryDirectory() as d:
        for rel, body in snippets.items():
            p = os.path.join(d, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "w", encoding="utf-8").write(body)
        assert kg.patch_pre_ampere(d, capability=(8, 6)) == []
        assert "float16" in open(os.path.join(
            d, "acestep/core/generation/handler/"
               "init_service_orchestrator.py"), encoding="utf-8").read()
        patched = kg.patch_pre_ampere(d, capability=(7, 5))
        assert sorted(patched) == sorted(snippets), patched
        for rel in snippets:
            body = open(os.path.join(d, rel), encoding="utf-8").read()
            assert "torch.float32" in body, rel
            assert "torch.float16" not in body, rel
        assert "torch.bfloat16" not in open(os.path.join(
            d, "acestep/llm_inference.py"), encoding="utf-8").read()
        assert kg.patch_pre_ampere(d, capability=(7, 5)) == []
        # GPU-na-ho (VM) ya pehle-se-patched (Kaggle): dono par []
        assert kg.patch_pre_ampere(d, capability=None) == []
    here = os.path.dirname(os.path.abspath(__file__))
    src = open(os.path.join(here, "ace_kaggle_generate.py"),
               encoding="utf-8").read()
    assert src.index("patch_pre_ampere(repo_dir)") < \
        src.index("from acestep.handler import")
    nb = json.load(open(os.path.join(here, "ace_kaggle.ipynb"),
                        encoding="utf-8"))
    nb_src = "\n".join("".join(c.get("source", [])) for c in nb["cells"])
    assert "patch_pre_ampere" in nb_src and "pre-Ampere" in nb_src


def test_auto_stop_timeout_contract():
    """Kaggle band insaan par nahi: hard timeout + akhiri cell auto-band."""
    import time as _t
    assert kg.MAX_SECONDS_DEFAULT == 2700
    old = kg.arm_timeout(1)
    if old is None:
        pass  # Windows par SIGALRM nahi — Kaggle Linux par hai
    else:
     try:
        try:
            _t.sleep(2)
            raise AssertionError("timeout nahi laga")
        except kg.GenerationTimeout:
            pass
     finally:
        kg.disarm_timeout(old)
    assert kg.arm_timeout(0) is None
    here = os.path.dirname(os.path.abspath(__file__))
    nb = json.load(open(os.path.join(here, "ace_kaggle.ipynb"),
                        encoding="utf-8"))
    cells = ["".join(c.get("source", [])) for c in nb["cells"]]
    gen = [c for c in cells if "--format wav" in c]
    # 16 Dec: notebook timeout poll budget 2400s ke andar (2250/2100),
    # pehle 3000/2700 tha — gaana bante-bante poll khatm ho jata tha.
    assert gen and "timeout 2250" in gen[0] and \
        "--max-seconds 2100" in gen[0], gen
    last = cells[-1]
    assert "AUTO-BAND" in last and "do_shutdown" in last and \
        "os._exit(0)" in last and "KAGGLE_KERNEL_RUN_TYPE" in last, \
        last[:200]
    # zip cell auto-band se pehle hai — band hone par file surakshit
    zi = next(i for i, c in enumerate(cells) if "make_archive" in c)
    assert zi < len(cells) - 1




def test_repaint_job_validation_and_params():
    import base64, hashlib
    blob = b"fake-mp3-bytes" * 100
    job = {"id": "rep1", "lyrics": "[Verse]\nदिल है",
           "task_type": "repaint",
           "src_audio_b64": base64.b64encode(blob).decode(),
           "src_audio_sha256": hashlib.sha256(blob).hexdigest(),
           "repainting_start": 11.0, "repainting_end": 17.0,
           "instruction": "sing the missing line", "duration": 48}
    with tempfile.NamedTemporaryFile("w", suffix=".json",
                                     delete=False) as f:
        json.dump({"jobs": [job]}, f)
        path = f.name
    try:
        jobs = kg.load_jobs(path)
        assert jobs[0]["task_type"] == "repaint"
        # galat sha = load par hi fail, quota nahi jalega
        bad = dict(job, src_audio_sha256="0" * 64)
        with open(path, "w") as f:
            json.dump({"jobs": [bad]}, f)
        _blocked = False
        try:
            kg.load_jobs(path)
        except ValueError:
            _blocked = True
        assert _blocked, "galat sha pass ho gaya"
        # text2music mein src aaye toh fail
        bad2 = dict(job, task_type="text2music")
        with open(path, "w") as f:
            json.dump({"jobs": [bad2]}, f)
        _blocked = False
        try:
            kg.load_jobs(path)
        except ValueError:
            _blocked = True
        assert _blocked, "text2music+src pass ho gaya"
    finally:
        os.unlink(path)
    # GenerationParams repaint fields asal mein jayein
    captured = {}

    class FakeParams:
        def __init__(self, caption=None, lyrics=None,
                     instrumental=None, vocal_language=None,
                     bpm=None, duration=None, thinking=None,
                     inference_steps=None, shift=None, seed=None,
                     lm_temperature=None, use_cot_caption=None,
                     use_cot_language=None, use_cot_metas=None,
                     timesignature=None, lm_cfg_scale=None,
                     guidance_scale=None, task_type=None,
                     src_audio=None, repainting_start=None,
                     repainting_end=None, instruction=None):
            captured.update(locals())

    full = dict(job, style="s", vocal_language="hi", bpm=84,
                thinking=True, instrumental=False, steps=8,
                shift=3.0, seed=7)
    with tempfile.NamedTemporaryFile(suffix=".mp3",
                                     delete=False) as f:
        f.write(blob)
        src = f.name
    try:
        kg.build_generation_params(FakeParams, full, True,
                                   src_audio_path=src)
    finally:
        os.unlink(src)
    assert captured["task_type"] == "repaint"
    assert captured["src_audio"] == src
    assert captured["repainting_start"] == 11.0
    assert captured["repainting_end"] == 17.0
    assert captured["shift"] == 3.0


def test_repaint_params_fail_loud_without_upstream_fields():
    class OldParams:
        def __init__(self, caption=None, lyrics=None,
                     instrumental=None, vocal_language=None,
                     bpm=None, duration=None, thinking=None,
                     inference_steps=None, shift=None, seed=None,
                     use_cot_caption=None):
            pass

    job = {"id": "rep1", "lyrics": "[Verse]\nदिल है",
           "style": "s", "vocal_language": "hi", "bpm": 84,
           "duration": 48, "thinking": True,
           "instrumental": False, "steps": 8, "shift": 3.0,
           "seed": 7, "task_type": "repaint",
           "repainting_start": 11.0, "repainting_end": 17.0}
    _blocked = False
    try:
        kg.build_generation_params(OldParams, job, True,
                                   src_audio_path=__file__)
    except RuntimeError:
        _blocked = True
    assert _blocked, "bina repaint field pass ho gaya"


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
        print("PASS", fn.__name__)
    print(f"{len(fns)}/{len(fns)} pass")
