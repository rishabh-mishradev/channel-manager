#!/usr/bin/env python3
"""Kaggle ACE machine jaanch (28 Dec): kernel pipe-by-pipe kasauti.

Saboot aadhar: ACE-Step Inference API docs (turbo shift 3.0, steps 8,
caption 512, lyrics 4096, duration 10-600, bpm 30-300, lm_cfg 2.0,
use_cot_* defaults), upstream initialize_service Tuple[str, bool],
Kaggle API enableGpu par card pakka nahi (P100 zamana cc 6.0).
"""
import array
import json
import math
import os
import struct
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ACE_DIR = os.path.join(os.path.dirname(HERE), "ace_kaggle")
sys.path.insert(0, ACE_DIR)
import ace_kaggle_generate as kg  # noqa: E402


def _wav_bytes(seconds=12, sample_rate=48000, channels=2, kind="sine"):
    frames = int(seconds * sample_rate)
    if kind == "float-nan":
        samples = array.array("f", [float("nan")] * frames * channels)
        fmt = struct.pack("<HHIIHH", 3, channels, sample_rate,
                          sample_rate * channels * 4, channels * 4, 32)
        data = samples.tobytes()
    else:
        vals = []
        for i in range(frames):
            v = 0 if kind == "silent" else int(
                12000 * math.sin(2 * math.pi * 440 * i / sample_rate))
            vals.extend([v] * channels)
        data = array.array("h", vals).tobytes()
        fmt = struct.pack("<HHIIHH", 1, channels, sample_rate,
                          sample_rate * channels * 2, channels * 2, 16)
    riff_size = 4 + (8 + len(fmt)) + (8 + len(data))
    return (b"RIFF" + struct.pack("<I", riff_size) + b"WAVE"
            + b"fmt " + struct.pack("<I", len(fmt)) + fmt
            + b"data" + struct.pack("<I", len(data)) + data)


class InitOk(unittest.TestCase):
    def test_tuple_bool_hi_faisla(self):
        # Upstream Tuple[str, bool]: wajah mein fail/error shabd na
        # ho tab bhi False matlab fail (purana code pass maan leta).
        self.assertFalse(kg._init_ok(("CUDA out of memory", False)))
        self.assertFalse(kg._init_ok(("Error initializing: x", False)))
        self.assertTrue(kg._init_ok(("initialized; vae missing "
                                     "warning", True)))
        self.assertTrue(kg._init_ok(True))
        self.assertFalse(kg._init_ok(False))
        self.assertTrue(kg._init_ok(None))


class PreAmpereFailClosed(unittest.TestCase):
    def test_ulta_file_gayab_toh_ruke(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(RuntimeError):
                kg.patch_pre_ampere(d, capability=(7, 5))

    def test_ulta_pattern_badla_toh_ruke(self):
        with tempfile.TemporaryDirectory() as d:
            for rel in kg._PRE_AMPERE_PATCHES:
                p = os.path.join(d, rel)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p, "w").write("# upstream badal gaya\n")
            with self.assertRaises(RuntimeError):
                kg.patch_pre_ampere(d, capability=(7, 5))

    def test_log_wording_badle_toh_gaana_na_ruke(self):
        snippets = {
            "acestep/core/generation/handler/"
            "init_service_orchestrator.py":
                "                    self.dtype = torch.float16\n"
                '                        "using fp16 now.")\n',
            "acestep/core/generation/handler/memory_utils.py":
                "            if cuda_supports_bfloat16("
                "_cuda_device_index(target_device)):\n"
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
                open(p, "w").write(body)
            patched = kg.patch_pre_ampere(d, capability=(7, 5))
            self.assertEqual(sorted(patched), sorted(snippets))
            self.assertEqual(kg.patch_pre_ampere(d, capability=(7, 5)),
                             [])


class RecipeFreeze(unittest.TestCase):
    def _job(self):
        return {"id": "t1", "lyrics": "[Verse]\nशब्द", "style": "ballad",
                "bpm": 84, "duration": 30, "seed": 42,
                "vocal_language": "hi", "thinking": True,
                "instrumental": False, "steps": 8, "shift": 3.0}

    def test_poori_recipe_freeze(self):
        class P:
            def __init__(self, caption="", lyrics="", instrumental=False,
                         vocal_language="hi", bpm=84, duration=30,
                         thinking=True, inference_steps=8, shift=1.0,
                         seed=-1, lm_temperature=0.85, lm_cfg_scale=9.0,
                         guidance_scale=7.0, timesignature="",
                         use_cot_caption=True, use_cot_language=True,
                         use_cot_metas=False):
                self.__dict__.update(locals())
                del self.self
        p = kg.build_generation_params(P, self._job(), True)
        self.assertEqual(p.shift, 3.0)
        self.assertEqual(p.inference_steps, 8)
        self.assertEqual(p.lm_temperature, 0.7)
        self.assertEqual(p.lm_cfg_scale, 2.0)
        self.assertEqual(p.guidance_scale, 1.0)
        self.assertEqual(p.timesignature, "4")
        self.assertIs(p.use_cot_caption, False)
        self.assertIs(p.use_cot_language, False)
        self.assertIs(p.use_cot_metas, True)

    def test_ulta_cot_caption_field_gayab_fail_loud(self):
        class P:
            def __init__(self, caption="", lyrics="", instrumental=False,
                         vocal_language="hi", bpm=84, duration=30,
                         thinking=True, inference_steps=8, shift=1.0,
                         seed=-1):
                pass
        with self.assertRaises(RuntimeError):
            kg.build_generation_params(P, self._job(), True)


class LoadJobsSakht(unittest.TestCase):
    def _file(self, job):
        fd, path = tempfile.mkstemp(suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"jobs": [job]}, f)
        self.addCleanup(os.unlink, path)
        return path

    def _job(self, **over):
        job = {"id": "t1", "lyrics": "[Verse]\nशब्द", "style": "ballad",
               "bpm": 84, "duration": 30, "seed": 42,
               "vocal_language": "hi"}
        job.update(over)
        return job

    def test_ulta_galat_type_ruke(self):
        for over in ({"seed": "42"}, {"seed": True}, {"seed": -2},
                     {"vocal_language": "Hindi!"},
                     {"thinking": "false"}, {"instrumental": 0}):
            with self.assertRaises(ValueError, msg=str(over)):
                kg.load_jobs(self._file(self._job(**over)))
        ok = kg.load_jobs(self._file(self._job()))
        self.assertEqual(ok[0]["seed"], 42)


class AudioJaanch(unittest.TestCase):
    def _write(self, blob, name="take.wav"):
        fd, path = tempfile.mkstemp(suffix="-" + name)
        with os.fdopen(fd, "wb") as f:
            f.write(blob)
        self.addCleanup(os.unlink, path)
        return path

    def test_achha_wav_pass(self):
        out = kg.validate_audio_file(self._write(_wav_bytes()))
        self.assertTrue(out["checked"])
        self.assertEqual(out["sample_rate"], 48000)
        self.assertGreaterEqual(out["seconds"], 11.9)

    def test_ulta_silent_nan_kata_corrupt_ruke(self):
        for blob in (_wav_bytes(kind="silent"),
                     _wav_bytes(kind="float-nan"),
                     _wav_bytes(seconds=3),
                     b"not a wav at all, just text padding......"):
            with self.assertRaises(ValueError):
                kg.validate_audio_file(self._write(blob))

    def test_mp3_decode_skip_sach(self):
        out = kg.validate_audio_file(self._write(b"\xff\xfb", "t.mp3"))
        self.assertFalse(out["checked"])


class FakeUpstream:
    """generate() ka poora chakkar bina GPU/network: fake acestep."""

    def __init__(self, test, wav_kind="sine"):
        self.calls = 0
        self.wav_kind = wav_kind
        outer = self

        class Handler:
            def initialize_service(self, **kw):
                return ("initialized", True)

        class LLM:
            def initialize(self, **kw):
                return ("initialized", True)

        class Params:
            def __init__(self, caption="", lyrics="", instrumental=False,
                         vocal_language="hi", bpm=84, duration=30,
                         thinking=True, inference_steps=8, shift=1.0,
                         seed=-1, lm_temperature=0.85, lm_cfg_scale=2.0,
                         guidance_scale=7.0, timesignature="",
                         use_cot_caption=True, use_cot_language=True,
                         use_cot_metas=True):
                self.__dict__.update(locals())
                del self.self

        class Config:
            def __init__(self, **kw):
                self.__dict__.update(kw)

        def generate_music(dit, llm, params, cfg, save_dir=None):
            outer.calls += 1
            os.makedirs(save_dir, exist_ok=True)
            with open(os.path.join(save_dir, "take.wav"), "wb") as f:
                f.write(_wav_bytes(kind=outer.wav_kind))
            return types.SimpleNamespace(success=True, error="")

        mods = {}
        for name in ("acestep", "acestep.handler",
                     "acestep.llm_inference", "acestep.inference"):
            mods[name] = types.ModuleType(name)
        mods["acestep.handler"].AceStepHandler = Handler
        mods["acestep.llm_inference"].LLMHandler = LLM
        mods["acestep.inference"].GenerationParams = Params
        mods["acestep.inference"].GenerationConfig = Config
        mods["acestep.inference"].generate_music = generate_music
        self._saved = {k: sys.modules.get(k) for k in mods}
        sys.modules.update(mods)
        self._cwd = os.getcwd()
        test.addCleanup(self.restore)

    def restore(self):
        os.chdir(self._cwd)
        for k, v in self._saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


class GenerateChakkar(unittest.TestCase):
    def _run(self, wav_kind="sine", deadline=None, capability=(7, 5)):
        fake = FakeUpstream(self, wav_kind=wav_kind)
        saved = {name: getattr(kg, name) for name in (
            "check_env", "ensure_repo", "prepare_model_cache",
            "ensure_torchaudio_stub", "_gpu_capability",
            "_upstream_sha")}
        kg.check_env = lambda: {
            "gpu": {"name": "Tesla T4", "vram_gb": 14.6, "count": 2}}
        kg.ensure_repo = lambda d: d
        kg.prepare_model_cache = lambda d: True
        kg.ensure_torchaudio_stub = lambda: False
        kg._gpu_capability = lambda: capability
        kg._upstream_sha = lambda d: "a" * 40
        self.addCleanup(lambda: [setattr(kg, k, v)
                                 for k, v in saved.items()])
        jobs = kg.load_jobs(None)[:1] + [
            dict(kg.load_jobs(None)[0], id="take2")]
        with tempfile.TemporaryDirectory() as out, \
                tempfile.TemporaryDirectory() as repo:
            manifest = kg.generate(jobs, out, repo, "wav",
                                   deadline=deadline)
            on_disk = json.load(open(os.path.join(out, "manifest.json"),
                                     encoding="utf-8"))
        return fake, manifest, on_disk

    def test_achha_take_audio_ready_saboot_samet(self):
        fake, manifest, on_disk = self._run()
        self.assertEqual(manifest["status"], "audio-ready")
        self.assertEqual(manifest["upstream_sha"], "a" * 40)
        self.assertEqual(manifest["gpu_capability"], [7, 5])
        entry = manifest["jobs"][0]
        self.assertTrue(entry["audio_checks"][0]["checked"])
        self.assertEqual(entry["timesignature"], "4")
        self.assertIs(entry["use_cot_language"], False)
        self.assertEqual(on_disk["status"], "audio-ready")
        self.assertEqual(fake.calls, 2)

    def test_ulta_silent_take_audio_ready_nahi(self):
        fake, manifest, _ = self._run(wav_kind="silent")
        self.assertEqual(manifest["status"], "error")
        self.assertIn("khaamosh", manifest["jobs"][0]["error"])

    def test_ulta_deadline_paar_take_shuru_nahi(self):
        import time
        fake, manifest, _ = self._run(deadline=time.monotonic() - 1)
        self.assertEqual(fake.calls, 0)
        self.assertEqual(manifest["status"], "error")
        self.assertIn("deadline", manifest["jobs"][0]["error"])

    def test_ulta_p100_gpu_download_se_pehle_ruke(self):
        with self.assertRaises(RuntimeError) as ctx:
            self._run(capability=(6, 0))
        self.assertIn("cc 6.0", str(ctx.exception))


class RepoAurNotebook(unittest.TestCase):
    def test_official_org_url(self):
        self.assertEqual(
            kg.ACE_REPO,
            "https://github.com/ACE-Music/ACE-Step-1.5.git")

    def test_notebook_script_sync(self):
        script = open(os.path.join(ACE_DIR, "ace_kaggle_generate.py"),
                      encoding="utf-8").read()
        nb = json.load(open(os.path.join(ACE_DIR, "ace_kaggle.ipynb"),
                            encoding="utf-8"))
        embedded = None
        for cell in nb["cells"]:
            src = "".join(cell.get("source") or [])
            if src.startswith("%%writefile ace_kaggle_generate.py\n"):
                embedded = src.split("\n", 1)[1]
                break
        self.assertEqual(embedded, script)
        cells = ["".join(c.get("source") or []) for c in nb["cells"]]
        # Pehla GPU-jaanch cell gire toh batch wahi rukta tha aur
        # manifest (asal wajah) banta hi nahi tha.
        self.assertIn("except Exception", cells[1])
        # Zip cell ace_out na ho toh crash nahi karega.
        zip_cell = next(c for c in cells if "make_archive" in c)
        self.assertIn("makedirs(out, exist_ok=True)", zip_cell)


if __name__ == "__main__":
    unittest.main(verbosity=2)
