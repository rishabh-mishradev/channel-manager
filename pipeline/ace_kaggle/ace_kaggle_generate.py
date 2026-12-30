#!/usr/bin/env python3
"""ACE-Step 1.5 asal gaana — Kaggle / Colab free GPU par (bina card).

Ye script Channel Manager ke HF-Space raaste ka batch/backup raasta hai:
HF ZeroGPU free quota sirf ~5 min GPU/roz (token ke saath), anonymous
~2 min — ek gaana fail ho toh quota khatm. Kaggle par phone-verified
free account ko GPU T4 x2 (16GB har card), ~30 GPU-ghante/hafte milte
hain, card nahi lagta. Ek session mein hafte ke saare take ban jaate hain.

Chalana (Kaggle notebook ace_kaggle.ipynb yehi karta hai):
  python ace_kaggle_generate.py --jobs jobs.json --out /kaggle/working/ace_out
  python ace_kaggle_generate.py --dry-run     # bina GPU/network, sirf jaanch
  python ace_kaggle_generate.py --check       # GPU + environment jaanch

Recipe wahi pakki wali (docs/ACE-STEP-PLAN.md): acestep-v15-turbo,
thinking=true, vocal_language=hi, bpm 84, steps 8 (turbo default),
shift=3.0 (turbo ka documented shift; GenerationParams default 1.0
base/SFT ke liye hai aur turbo par khud sudharta NAHI — 28 Dec tak
yeh gayab tha, gaana galat timestep schedule par ban raha tha),
lm_temperature=0.7 (consistency range ka neeche wala sira),
use_cot_caption=false (frozen caption LM dobara nahi likhega),
use_cot_language=false (vocal_language=hi pakka), timesignature=4,
lm_cfg_scale=2.0, guidance_scale=1.0 (turbo maan) — recipe poori
freeze, upstream default badle toh gaana nahi badlega.
T4 16GB par 1.7B LM aaram se aata hai; backend 'pt' (PyTorch) rakha hai
kyunki vLLM/flash-attn Kaggle par install mein phansta hai aur T4
(Turing) par flash-attn chalta bhi nahi.

Koi secret nahi chahiye: model public hai, HF token bina download hota
hai. Token kabhi is file/jobs mein mat likho.
"""
import argparse, base64, glob, hashlib, json, os, re, shutil, signal, subprocess, sys, tempfile, threading, time, types

# HF Xet download Kaggle par atak jata hai (~1.6 MB/s); band karne par
# aam HTTP download ~11 MB/s chalta hai. Ye kisi bhi HF import se
# PEHLE set hona chahiye, isliye file ke sabse upar hai.
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

# Input-pipe (28 Dec): default style/lyrics pehle alag recipe +
# Roman Hinglish the — jobs.json bina manual run bekar input
# gaata tha. Ab default wahi frozen recipe hai jo nightly
# payload banata hai (caption dedupe ke baad wala roop).
DEFAULT_STYLE = ("Emotional Indian Hindi romantic sad acoustic "
                 "ballad, dry upfront male lead vocal, light subtle "
                 "tabla, no reverb, no backing vocals, no heavy "
                 "drums, slow gentle tempo, intimate studio "
                 "recording, sparse acoustic piano and soft guitar "
                 "only, sing each Hindi word slowly and distinctly, "
                 "short pauses between lines, clear Hindi "
                 "enunciation, no mumbling, no humming, clear Hindi "
                 "pronunciation, every word clearly sung")
# Official org ab ACE-Music hai (Dec 2026 README/articles); purana
# ACE-Step naam sirf GitHub redirect se chalta tha — redirect kabhi
# toote ya naam koi aur le le toh kernel galat code clone karega.
ACE_REPO = "https://github.com/ACE-Music/ACE-Step-1.5.git"
# Floating main = har run alag upstream aa sakta hai. Pakka pin
# chahiye toh ACE_REPO_REF mein commit SHA do; bina pin ke bhi
# asal SHA manifest mein likha jayega (provenance, andaza nahi).
# Kaggle quota session khula rehne par bhi kat-ta hai — generation ki
# hard seema. Notebook ka akhiri cell iske baad session khud band
# karta hai; koi insaan band karne aaye, is par bharosa nahi.
MAX_SECONDS_DEFAULT = 2700  # 45 minute: download+generation ke liye kaafi

class GenerationTimeout(RuntimeError):
    pass

def arm_timeout(seconds):
    """SIGALRM se hard timeout. seconds<=0 ya signal na mile toh None."""
    if not seconds or int(seconds) <= 0 or not hasattr(signal, "SIGALRM"):
        return None
    def _boom(signum, frame):
        raise GenerationTimeout(
            f"generation {int(seconds)}s seema paar — quota bachane "
            "ke liye khud band kiya gaya")
    old = signal.signal(signal.SIGALRM, _boom)
    signal.alarm(int(seconds))
    return old

def disarm_timeout(old):
    if old is None:
        return
    signal.alarm(0)
    signal.signal(signal.SIGALRM, old)

# Rishabh ke diye hue lyrics, Devanagari singing roop mein
# (Roman display shabd wahi, badle nahi; ACE ko Devanagari hi).
DEFAULT_JOBS = [
    {"id": "take1", "vocal_language": "hi", "bpm": 84,
     "duration": 30, "seed": 911529694, "style": DEFAULT_STYLE,
     "thinking": True, "instrumental": False, "steps": 8,
     "shift": 3.0,
     "lyrics": "[Verse]\nअभी शौक के लिए लिखता हूँ\n"
               "कभी ज़रूरत बन जाएगी\n"
               "आज लफ़्ज़ों में बयान करता हूँ\n"
               "कल यही मोहब्बत बन जाएगी"},
]

def load_jobs(path):
    """Jobs JSON: list, ya {'jobs': [...]}. Har job mein id+lyrics pakke."""
    if not path:
        # Default raasta bhi wahi defaults/validation se guzre:
        # pehle DEFAULT_JOBS bina thinking/instrumental ke lautta
        # tha aur generate() KeyError par har take gira deta tha.
        jobs = [dict(j) for j in DEFAULT_JOBS]
    else:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        jobs = data["jobs"] if isinstance(data, dict) else data
        _shared = data.get("src_audio") if isinstance(
            data, dict) else None
        if isinstance(_shared, dict) and isinstance(jobs, list):
            for _j in jobs:
                if isinstance(_j, dict) and _j.get(
                        "task_type") == "repaint" and not _j.get(
                        "src_audio_b64"):
                    _j["src_audio_b64"] = _shared.get("b64")
                    _j.setdefault("src_audio_sha256",
                                  _shared.get("sha256"))
    if not isinstance(jobs, list) or not jobs:
        raise ValueError("jobs file mein kam se kam 1 job chahiye")
    seen = set()
    for j in jobs:
        if not j.get("id") or not str(j.get("lyrics", "")).strip():
            raise ValueError(f"har job mein id aur lyrics pakke: {j!r:.120}")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", str(j["id"])):
            raise ValueError(f"job id surakshit nahi hai: {j['id']!r}")
        if j["id"] in seen:
            raise ValueError(f"duplicate job id: {j['id']}")
        seen.add(j["id"])
        j.setdefault("style", DEFAULT_STYLE)
        j.setdefault("vocal_language", "hi")
        j.setdefault("bpm", 84)
        j.setdefault("duration", 30)
        j.setdefault("seed", -1)
        j.setdefault("thinking", True)
        j.setdefault("instrumental", False)
        j.setdefault("steps", 8)
        j.setdefault("shift", 3.0)
        # Input-pipe (28 Dec): type sakhti — pehle thinking/
        # instrumental "false" string bool() se True ban jata tha
        # (instrumental gaana bina awaaz!), vocal_language "en",
        # bpm 84.9, seed True/huge, style int sab chal jata tha.
        # Galat input GPU/quota se pehle saaf wajah se ruke.
        if not isinstance(j["lyrics"], str) \
                or not isinstance(j["style"], str) \
                or not j["style"].strip():
            raise ValueError(f"{j['id']}: lyrics/style string pakke")
        if j["vocal_language"] != "hi":
            raise ValueError(
                f"{j['id']}: vocal_language 'hi' pakka hai, "
                f"mila {j['vocal_language']!r}")
        for _k, _lo, _hi in (("bpm", 40, 240),
                             ("duration", 10, 300),
                             ("steps", 1, 20),
                             ("seed", -1, 2147483647)):
            _v = j[_k]
            if isinstance(_v, bool) or not isinstance(_v, int) \
                    or not (_lo <= _v <= _hi):
                raise ValueError(
                    f"{j['id']}: {_k} {_lo}..{_hi} int hona chahiye")
        for _k in ("thinking", "instrumental"):
            if not isinstance(j[_k], bool):
                raise ValueError(f"{j['id']}: {_k} bool hona chahiye")
        if j["instrumental"] is not False:
            raise ValueError(
                f"{j['id']}: instrumental False pakka hai — "
                "gaana vocal hai, bina awaaz wala take bekar hai")
        # Turbo shift sirf 3.0: galat shift quota jalakar mumbling
        # dega, isliye job load par hi saaf wajah ke saath ruko.
        if isinstance(j["shift"], bool) or not isinstance(
                j["shift"], (int, float)) or float(j["shift"]) != 3.0:
            raise ValueError(
                f"{j['id']}: shift acestep-v15-turbo ke liye 3.0 "
                f"pakka hai, mila {j['shift']!r}")
        if len(j["style"]) > 512:
            raise ValueError(
                f"{j['id']}: caption {len(j['style'])} akshar, "
                "documented seema 512 — kata caption nahi chalega")
        if len(j["lyrics"]) > 4096:
            raise ValueError(
                f"{j['id']}: lyrics {len(j['lyrics'])} akshar, "
                "documented seema 4096 — kate shabd nahi chalenge")
        # Seed/language/bool bhi load par hi parkho: galat type
        # generation ke beech mein girta tha (quota jala) ya
        # bool("false")=True bankar thinking ulta chala deta tha.
        if isinstance(j["seed"], bool) or not isinstance(
                j["seed"], int) or not (-1 <= j["seed"] <= 2147483647):
            raise ValueError(
                f"{j['id']}: seed -1 ya 0..2147483647 int ho, "
                f"mila {j['seed']!r}")
        if not isinstance(j["vocal_language"], str) or not re.fullmatch(
                r"[a-z]{2,3}|unknown", j["vocal_language"]):
            raise ValueError(
                f"{j['id']}: vocal_language ISO code ho (hi/en/"
                f"unknown), mila {j['vocal_language']!r}")
        for _flag in ("thinking", "instrumental"):
            if not isinstance(j[_flag], bool):
                raise ValueError(
                    f"{j['id']}: {_flag} bool ho, mila {j[_flag]!r}")
        # Repaint (29 Dec, Rishabh: kaat-ke-lagaya nahi chahiye):
        # near-miss gaane ka gayab hissa model khud poora gaana
        # sun kar dobara gaata hai. task_type sirf text2music ya
        # repaint; repaint par src audio + window pakka, warna
        # GPU/quota jalne se pehle saaf fail. text2music par src
        # aaye toh bhi fail — galat job chup-chaap nahi chalega.
        j.setdefault("task_type", "text2music")
        if j["task_type"] not in ("text2music", "repaint"):
            raise ValueError(
                f"{j['id']}: task_type text2music/repaint hi ho, "
                f"mila {j['task_type']!r}")
        if j["task_type"] == "repaint":
            _b64 = j.get("src_audio_b64")
            if not isinstance(_b64, str) or not _b64 \
                    or len(_b64) > 1_000_000:
                raise ValueError(
                    f"{j['id']}: repaint src_audio_b64 pakka "
                    "chahiye (<=1,000,000 akshar)")
            try:
                _blob = base64.b64decode(_b64, validate=True)
            except Exception:
                raise ValueError(
                    f"{j['id']}: src_audio_b64 asal base64 nahi")
            if not _blob or len(_blob) > 700_000:
                raise ValueError(
                    f"{j['id']}: repaint src audio "
                    f"{len(_blob)} bytes, cap 700,000")
            _sha = j.get("src_audio_sha256")
            if not isinstance(_sha, str) or not re.fullmatch(
                    r"[0-9a-f]{64}", _sha) or hashlib.sha256(
                    _blob).hexdigest() != _sha:
                raise ValueError(
                    f"{j['id']}: src_audio_sha256 mail nahi khata")
            _rs, _re = (j.get("repainting_start"),
                        j.get("repainting_end"))
            for _v in (_rs, _re):
                if isinstance(_v, bool) or not isinstance(
                        _v, (int, float)):
                    raise ValueError(
                        f"{j['id']}: repainting_start/end number "
                        "pakke chahiye")
            if not (0 <= float(_rs) < float(_re)
                    <= float(j["duration"]) + 1.0) \
                    or float(_re) - float(_rs) < 1.0:
                raise ValueError(
                    f"{j['id']}: repaint window "
                    f"{_rs}..{_re} duration {j['duration']} ke "
                    "andar >=1s pakka chahiye")
            _ins = j.get("instruction", "")
            if not isinstance(_ins, str) or len(_ins) > 500:
                raise ValueError(
                    f"{j['id']}: instruction <=500 akshar string")
        elif j.get("src_audio_b64"):
            raise ValueError(
                f"{j['id']}: text2music job mein src_audio_b64 "
                "nahi aana chahiye")
        # Input-pipe (28 Dec): Roman/Hinglish lyrics ACE par
        # mumbling dete hain — sirf Devanagari (section header chhodkar).
        if re.search(r"[A-Za-z]", "\n".join(
                ln for ln in j["lyrics"].splitlines()
                if not (ln.strip().startswith("[")
                        and ln.strip().endswith("]")))):
            raise ValueError(
                f"{j['id']}: lyrics mein Roman/Hinglish hai — "
                "ACE ko pure Devanagari hi jayenge")
    return jobs


def default_out():
    if os.path.isdir("/kaggle/working"):
        return "/kaggle/working/ace_out"
    if os.path.isdir("/content"):
        return "/content/ace_out"
    return os.path.join(os.getcwd(), "ace_out")


def default_repo_dir():
    if os.path.isdir("/kaggle/working"):
        return "/kaggle/working/ACE-Step-1.5"
    if os.path.isdir("/content"):
        return "/content/ACE-Step-1.5"
    return os.path.join(os.getcwd(), "ACE-Step-1.5")


def check_env():
    """GPU/environment ki imaandar jaanch — kuch install nahi karta."""
    info = {"python": sys.version.split()[0],
            "platform": "kaggle" if os.path.isdir("/kaggle/working")
                        else "colab" if os.path.isdir("/content") else "local",
            "ffmpeg": bool(shutil.which("ffmpeg")), "gpu": None,
            "torch": None, "acestep_importable": False}
    try:
        import torch
        info["torch"] = torch.__version__
        if torch.cuda.is_available():
            info["gpu"] = {"name": torch.cuda.get_device_name(0),
                           "vram_gb": round(
                               torch.cuda.get_device_properties(0)
                               .total_memory / 2**30, 1),
                           "count": torch.cuda.device_count()}
    except Exception as e:
        info["torch_error"] = f"{type(e).__name__}: {e}"[:200]
    try:
        import acestep  # noqa: F401
        info["acestep_importable"] = True
    except Exception:
        pass  # C49:OPTIONAL-IMPORT
    info["ready_for_generation"] = bool(info["gpu"])
    if not info["gpu"]:
        info["note"] = ("GPU nahi mila — Kaggle mein Settings > Accelerator "
                        "> GPU T4 x2 chuno (phone verify pakka), Colab mein "
                        "Runtime > Change runtime type > T4 GPU.")
    return info


def _log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def _dir_mb(path):
    total = 0
    for root, _d, names in os.walk(path):
        for n in names:
            try:
                total += os.path.getsize(os.path.join(root, n))
            except OSError:
                pass  # C49:STAT-GUARD
    return total / 2**20


def _progress_watch(path, stop):
    """Download ke dauraan har 30 sec mein size log — screen khaali
    dekh kar 'atka hai kya' wala andaza khatm."""
    t0 = time.time()
    while not stop.wait(30):
        _log(f"download progress: {_dir_mb(path):.0f} MB "
             f"({int(time.time()-t0)}s se chal raha hai)")


# Kaggle Python 3.13 + torch 2.11 (cu130) deta hai, par ACE-Step
# requirements Linux par torch/torchaudio==2.10.0+cu128 pin karta hai
# (pyproject requires-python <3.13). Woh pin pip se thopne par Kaggle
# ka torch downgrade ho jata hai aur torchaudio load fail hota hai
# (extension/torchcodec mismatch). Isliye torch-parivaar ke pin kabhi
# install nahi karte — Kaggle/Colab ka pehle se laga torch hi chalega,
# aur torchaudio toote toh neeche wala soundfile stub sambhal lega.
_DROP_PKGS = {"torch", "torchvision", "torchaudio", "torchcodec",
              "torchao", "flash-attn", "flash_attn"}


def clean_requirements(lines):
    """ACE requirements se flash-attn + torch-parivaar pin hatao."""
    out = []
    for line in lines:
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if "download.pytorch.org" in s:
            continue  # pin wale index ki zaroorat hi nahi bachi
        name = re.split(r"[<>=!~;\[@ ]", s, 1)[0].strip().lower()
        if name in _DROP_PKGS or "flash" in name:
            continue
        out.append(line if line.endswith("\n") else line + "\n")
    return out


def _stub_resample(waveform, orig_freq, new_freq):
    """torchaudio.functional.resample ka stub — scipy resample_poly
    (achhi quality), na ho toh torch linear interpolate."""
    orig_freq, new_freq = int(orig_freq), int(new_freq)
    if orig_freq == new_freq:
        return waveform
    try:
        from math import gcd
        import numpy as np
        from scipy.signal import resample_poly
        g = gcd(orig_freq, new_freq)
        x = waveform.detach().cpu().numpy()
        y = resample_poly(x, new_freq // g, orig_freq // g, axis=-1)
        import torch
        return torch.from_numpy(np.ascontiguousarray(y)).to(
            waveform.dtype).to(waveform.device)
    except Exception:
        import torch.nn.functional as F
        n = max(1, round(waveform.shape[-1] * new_freq / orig_freq))
        return F.interpolate(waveform.float().unsqueeze(0), size=n,
                             mode="linear", align_corners=False)[0].to(
                                 waveform.dtype)


def _make_torchaudio_stub():
    """Asli torchaudio load na ho toh soundfile par chalne wala stub:
    load/save/functional.resample/transforms.Resample — ACE-Step ke
    audio_utils/io_audio ko yehi chaar chahiye. Gaana soundfile se
    wav/flac banta hai, quality mein koi katauti nahi."""
    stub = types.ModuleType("torchaudio")
    stub.__version__ = "stub-soundfile"

    def load(path, *a, **kw):
        import soundfile as sf
        import torch
        data, sr = sf.read(str(path), always_2d=True, dtype="float32")
        return torch.from_numpy(data.T.copy()), int(sr)

    def save(path, tensor, sample_rate, channels_first=True, **kw):
        import soundfile as sf
        x = tensor.detach().cpu()
        if x.dim() == 2 and channels_first:
            x = x.transpose(0, 1)
        ext = os.path.splitext(str(path))[1].lower()
        fmt = {".wav": "WAV", ".flac": "FLAC", ".ogg": "OGG"}.get(ext)
        if fmt is None:
            raise RuntimeError(f"stub torchaudio {ext} nahi likh sakta "
                               "(wav/flac rakho)")
        sf.write(str(path), x.contiguous().numpy(), int(sample_rate),
                 format=fmt)

    functional = types.ModuleType("torchaudio.functional")
    functional.resample = _stub_resample
    transforms = types.ModuleType("torchaudio.transforms")

    class Resample:
        def __init__(self, orig_freq, new_freq, **kw):
            self.orig_freq, self.new_freq = orig_freq, new_freq

        def __call__(self, waveform):
            return _stub_resample(waveform, self.orig_freq, self.new_freq)

    transforms.Resample = Resample
    stub.load, stub.save = load, save
    stub.functional, stub.transforms = functional, transforms
    return stub


def ensure_torchaudio_stub(force=False):
    """torchaudio import + asal load jaancho; toota ho toh stub lagao.
    Lautata hai True agar stub laga. ACE import se PEHLE chalana hai,
    warna audio_utils ka `import torchaudio` wahi gir jayega."""
    if not force:
        try:
            import torchaudio
            # Sirf import kaafi nahi: torchcodec/ffmpeg mismatch par
            # import chal jata hai, load girta hai. Chhoti wav se jaancho.
            import soundfile as sf
            with tempfile.TemporaryDirectory() as d:
                p = os.path.join(d, "probe.wav")
                sf.write(p, [0.0] * 480, 48000, format="WAV")
                torchaudio.load(p)
            return False
        except Exception as e:
            _log(f"torchaudio toota mila ({type(e).__name__}: "
                 f"{str(e)[:160]}) — soundfile stub laga raha hoon")
    stub = _make_torchaudio_stub()
    for name in [m for m in sys.modules
                 if m == "torchaudio" or m.startswith("torchaudio.")]:
        del sys.modules[name]
    sys.modules["torchaudio"] = stub
    sys.modules["torchaudio.functional"] = stub.functional
    sys.modules["torchaudio.transforms"] = stub.transforms
    return True


# Kaggle T4 = Turing, compute capability 7.5 (pre-Ampere): native
# bfloat16 nahi hai, isliye upstream ACE-Step DiT/VAE ko float16
# deta hai (init_service_orchestrator + memory_utils._get_vae_dtype)
# aur LM ko bfloat16 (llm_inference). bf16-trained weights float16
# mein overflow karke "Generation produced NaN or Inf latents" par
# girte hain — upstream ka apna hint bhi yahi hai: float32 chalao.
# float32 dheema hai par NaN-free; offload_to_cpu pehle se on hai,
# isliye T4 16GB mein DiT/LM baari-baari aa jaate hain. Patch sirf
# cc<8.0 par lagta hai, Ampere+ par kuch nahi badalta.
_PRE_AMPERE_PATCHES = {
    "acestep/core/generation/handler/init_service_orchestrator.py": [
        ("                    self.dtype = torch.float16\n",
         "                    self.dtype = torch.float32  # pre-Ampere NaN patch\n"),
        # Sirf log-line hai — wording badle toh gaana nahi rukega.
        ('"using float16 instead of bfloat16."',
         '"using float32 instead of bfloat16 (pre-Ampere NaN patch)."',
         False),
    ],
    "acestep/core/generation/handler/memory_utils.py": [
        ("            if cuda_supports_bfloat16(_cuda_device_index(target_device)):\n"
         "                return torch.bfloat16\n"
         "            return torch.float16\n",
         "            if cuda_supports_bfloat16(_cuda_device_index(target_device)):\n"
         "                return torch.bfloat16\n"
         "            return torch.float32  # pre-Ampere NaN patch (VAE)\n"),
    ],
    "acestep/llm_inference.py": [
        ('                if device in ["cuda", "xpu"]:\n'
         "                    self.dtype = torch.bfloat16\n",
         '                if device in ["cuda", "xpu"]:\n'
         "                    self.dtype = torch.float32  # pre-Ampere NaN patch (LM)\n"),
    ],
}


def _gpu_capability():
    try:
        import torch
        if torch.cuda.is_available():
            return torch.cuda.get_device_capability(0)
    except Exception:
        pass  # C49:OPTIONAL-IMPORT
    return None


def patch_pre_ampere(repo_dir, capability=None):
    """T4/pre-Ampere (cc<8.0) par cloned ACE-Step ko float32 karo.
    Lautata hai patched fileon ki list; Ampere+/GPU-na-ho toh [].
    Idempotent: dobara chalane par kuch nahi badalta. ACE import se
    PEHLE chalana hai (ensure_repo yehi karta hai)."""
    if capability is None:
        capability = _gpu_capability()
    if capability is None or tuple(capability) >= (8, 0):
        return []
    os.environ.setdefault("ACESTEP_DTYPE", "float32")
    patched = []
    for rel, pairs in _PRE_AMPERE_PATCHES.items():
        path = os.path.join(repo_dir, rel)
        if not os.path.exists(path):
            # Fail-closed: T4 par patch bina gaana NaN/mumbling
            # banega aur quota jalega — pehle sirf log hota tha,
            # generation aage badh jati thi. Upstream badla hai toh
            # wajah manifest mein saaf mile, bekar take nahi.
            raise RuntimeError(
                f"pre-Ampere float32 patch: {rel} nahi mili — "
                "upstream badla hoga; T4 par bina patch NaN gaana "
                "banega, isliye generation roki gayi")
        src = open(path, encoding="utf-8").read()
        new = src
        for pair in pairs:
            old, repl = pair[0], pair[1]
            critical = len(pair) < 3 or pair[2]
            if repl in new:
                continue  # pehle se patched
            if old not in new:
                if not critical:
                    continue
                raise RuntimeError(
                    f"pre-Ampere float32 patch: {rel} mein ummeed "
                    "wala code nahi mila — upstream badla hoga; "
                    "T4 par bina patch NaN gaana banega, isliye "
                    "generation roki gayi")
            new = new.replace(old, repl, 1)
        if new != src:
            open(path, "w", encoding="utf-8").write(new)
            patched.append(rel)
    if patched:
        _log(f"pre-Ampere (cc {capability[0]}.{capability[1]}) float32 "
             f"patch laga: {', '.join(patched)}")
    return patched


def ensure_repo(repo_dir):
    """ACE-Step 1.5 clone + deps (flash-attn aur torch-parivaar pin
    hata kar — wajah upar _DROP_PKGS par). Pehle se ho toh dobara nahi."""
    if not os.path.isdir(os.path.join(repo_dir, "acestep")):
        subprocess.run(["git", "clone", "--depth", "1", ACE_REPO, repo_dir],
                       check=True)
        ref = os.environ.get("ACE_REPO_REF", "").strip()
        if ref:
            if not re.fullmatch(r"[0-9a-fA-F]{7,64}", ref):
                raise RuntimeError(
                    "ACE_REPO_REF commit SHA hona chahiye, mila "
                    f"{ref[:40]!r} — galat pin par generation nahi")
            subprocess.run(["git", "-C", repo_dir, "fetch", "--depth",
                            "1", "origin", ref], check=True)
            subprocess.run(["git", "-C", repo_dir, "checkout", "-q",
                            "FETCH_HEAD"], check=True)
            _log(f"upstream ACE-Step pin laga: {ref}")
    # v2 marker: purane marker wale session mein bhi naye saaf deps
    # ek baar phir lagein (purana run torch downgrade kar chuka tha).
    marker = os.path.join(repo_dir, ".ace_deps_installed_v2")
    if not os.path.exists(marker):
        req = os.path.join(repo_dir, "requirements.txt")
        lines = clean_requirements(open(req, encoding="utf-8")) \
            if os.path.exists(req) else []
        clean = os.path.join(repo_dir, "req_kaggle.txt")
        open(clean, "w", encoding="utf-8").writelines(lines)
        subprocess.run([sys.executable, "-m", "pip", "install", "-q",
                        "-r", clean], check=True)
        # pip editable install ("-e") BILKUL nahi: Kaggle Python 3.13 par
        # ACE-Step ka build/editable install fail hota hai. Package ko
        # install karne ki zaroorat hi nahi — cloned repo ka path
        # sys.path mein daal kar seedha wahi se import hota hai
        # (generate() bhi yehi karta hai).
        open(marker, "w").write("ok\n")
    patch_pre_ampere(repo_dir)  # T4 float16 NaN — import se pehle
    if repo_dir not in sys.path:
        sys.path.insert(0, repo_dir)
    return repo_dir


_CACHE_MODELS = ("acestep-v15-turbo", "acestep-5Hz-lm-1.7B")


def _has_model_weights(model_dir):
    weight_suffixes = (".safetensors", ".bin", ".pt", ".pth")
    for root, _dirs, files in os.walk(model_dir):
        for name in files:
            path = os.path.join(root, name)
            if (name.lower().endswith(weight_suffixes)
                    and os.path.isfile(path) and os.path.getsize(path) > 0):
                return True
    return False


def prepare_model_cache(repo_dir, cache_dir=None):
    """Mount a verified Kaggle dataset cache without copying its weights.

    An explicitly configured but incomplete cache fails closed so an
    accidental cache miss cannot silently trigger another 9-10GB download.
    """
    cache_dir = (cache_dir or os.environ.get("ACE_MODEL_CACHE_DIR") or "").strip()
    if not cache_dir:
        candidates = glob.glob(
            os.path.join("/kaggle/input", "*", "ace-model-cache.json"))
        if len(candidates) > 1:
            raise RuntimeError(
                "multiple ACE model caches attached; set ACE_MODEL_CACHE_DIR")
        if not candidates:
            if os.environ.get("ACE_REQUIRE_MODEL_CACHE", "").strip().lower() \
                    == "true":
                raise RuntimeError(
                    "ACE model cache required but missing — refusing "
                    "9-10GB model download")
            _log("model cache nahi mila; upstream model download karega "
                 "(pehli baar ~9-10GB)")
            return False
        cache_dir = os.path.dirname(candidates[0])

    cache_dir = os.path.abspath(cache_dir)
    if os.path.islink(cache_dir) or not os.path.isdir(cache_dir):
        raise RuntimeError("ACE_MODEL_CACHE_DIR missing/unsafe — "
                           "model download fail-fast")
    manifest_path = os.path.join(cache_dir, "ace-model-cache.json")
    try:
        with open(manifest_path, encoding="utf-8") as handle:
            manifest = json.load(handle)
    except (OSError, ValueError) as exc:
        raise RuntimeError(
            f"ACE model cache manifest unreadable — model download fail-fast: "
            f"{type(exc).__name__}") from exc
    models = manifest.get("models") if isinstance(manifest, dict) else None
    if (not isinstance(manifest, dict)
            or type(manifest.get("schema_version")) is not int
            or manifest["schema_version"] != 1
            or manifest.get("complete") is not True
            or not isinstance(models, list)
            or not all(model in models for model in _CACHE_MODELS)):
        raise RuntimeError(
            "ACE model cache manifest incomplete/unsupported — "
            "model download fail-fast")

    source_root = os.path.join(cache_dir, "checkpoints")
    if os.path.islink(source_root) or not os.path.isdir(source_root):
        raise RuntimeError("ACE model cache checkpoints missing/unsafe — "
                           "model download fail-fast")
    for model in _CACHE_MODELS:
        model_path = os.path.join(source_root, model)
        if (os.path.islink(model_path) or not os.path.isdir(model_path)
                or not _has_model_weights(model_path)):
            raise RuntimeError(
                f"ACE model cache {model} missing/empty weights — "
                "model download fail-fast")

    target_root = os.path.join(repo_dir, "checkpoints")
    os.makedirs(target_root, exist_ok=True)
    for name in os.listdir(source_root):
        source = os.path.join(source_root, name)
        target = os.path.join(target_root, name)
        if os.path.lexists(target):
            if os.path.islink(target) and os.path.realpath(target) == \
                    os.path.realpath(source):
                continue
            if os.path.isdir(target) and not os.listdir(target):
                os.rmdir(target)
            else:
                raise RuntimeError(
                    f"checkpoint path already exists; refusing cache overlay: "
                    f"{name}")
        os.symlink(source, target, target_is_directory=os.path.isdir(source))
    _log("complete ACE model cache mounted; no model copy/download needed")
    return True


def _upstream_sha(repo_dir):
    """Cloned upstream ka asal commit SHA (manifest provenance).
    Floating main par har run ka code alag ho sakta hai — kaun sa
    code chala, ye manifest mein dikhna chahiye, andaza nahi."""
    try:
        out = subprocess.run(
            ["git", "-C", repo_dir, "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=30)
        sha = out.stdout.strip()
        return sha if re.fullmatch(r"[0-9a-f]{40}", sha) else None
    except Exception:
        return None  # C49:OPTIONAL-IMPORT


def _init_ok(result):
    """initialize_* ka nateeja sakhti se padho: False, (False, wajah),
    {'success': False} ya error-wali string = fail. None/True = theek
    (kuch version kuch lautate hi nahi)."""
    if result is None or result is True:
        return True
    if result is False:
        return False
    if isinstance(result, (tuple, list)):
        # Upstream initialize_service Tuple[str, bool] lautata hai
        # (status_msg, True/False) — bool hi asal faisla hai. Pehle
        # sirf string padhi jati thi: ("CUDA out of memory", False)
        # jaisi wajah mein fail/error shabd na ho toh init safal
        # maan liya jata tha aur 6 take mare model par jalte the.
        for item in reversed(result):
            if isinstance(item, bool):
                return item
        return bool(result) and _init_ok(result[0])
    if isinstance(result, dict):
        if "success" in result:
            return bool(result["success"])
        return not result.get("error")
    if isinstance(result, str):
        low = result.lower()
        return not any(w in low for w in
                       ("fail", "error", "not initialized", "missing"))
    return bool(result)


def _write_manifest(out_dir, manifest):
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "manifest.json"), "w",
              encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)


def build_generation_params(params_cls, job, llm_present,
                            src_audio_path=None):
    """GenerationParams pakki recipe ke saath. Upstream field badle
    toh shift chup-chaap girne nahi dunga: shift field na mile toh
    saaf fail (galat schedule par gaana banakar quota jalana band).
    Baaki optional field (lm_temperature/use_cot_caption) signature
    dekh kar hi jayenge."""
    import inspect
    fields = set(inspect.signature(params_cls).parameters)
    if "shift" not in fields:
        raise RuntimeError(
            "upstream GenerationParams mein shift field nahi mila — "
            "turbo shift=3.0 bina gaana nahi banega (recipe sach "
            "manifest mein dikhna chahiye, andaza nahi)")
    # Type coercion nahi: load_jobs validated shape hi aayega,
    # direct caller galat type de toh yahin saaf fail ("false"
    # string instrumental True ban kar bina-awaaz gaana band).
    for _k in ("thinking", "instrumental"):
        if not isinstance(job.get(_k), bool):
            raise ValueError(f"{_k} bool hona chahiye")
    kwargs = dict(
        caption=job["style"], lyrics=job["lyrics"],
        instrumental=job["instrumental"],
        vocal_language=job["vocal_language"], bpm=job["bpm"],
        duration=job["duration"],
        thinking=job["thinking"] and bool(llm_present),
        inference_steps=job.get("steps", 8),
        shift=float(job.get("shift", 3.0)),
        seed=job["seed"])
    if "lm_temperature" in fields:
        kwargs["lm_temperature"] = 0.7
    # Frozen caption recipe ka dil hai: field gayab ho toh LM caption
    # dobara likhega aur freeze jhootha ho jayega — shift ki tarah
    # fail-loud, chup-chaap mumbling nahi.
    if "use_cot_caption" not in fields:
        raise RuntimeError(
            "upstream GenerationParams mein use_cot_caption field "
            "nahi mila — frozen caption LM dobara likh dega, "
            "recipe sach bina gaana nahi banega")
    kwargs["use_cot_caption"] = False
    # Baaki recipe bhi freeze karo, upstream default par mat chhodo:
    # - use_cot_language=False: vocal_language=hi pakka hai, LM
    #   detection use badal nahi sakta.
    # - use_cot_metas=True: keyscale/timesignature ke liye LM
    #   chahiye, par bpm/duration hamare diye hue preserve hote
    #   hain (LM sirf missing metas bharta hai).
    # - timesignature="4": HF raasta bhi "4" bhejta hai; Kaggle par
    #   khaali tha, LM har take mein 3/4 bhi chun sakta tha aur
    #   4-line ballad ki taal bigadti thi.
    # - lm_cfg_scale=2.0 / guidance_scale=1.0: documented default /
    #   turbo ka auto-corrected maan — explicit taaki manifest
    #   sach dikhaye aur upstream default badle toh recipe na badle.
    if job.get("task_type") == "repaint":
        # Upstream field gayab ho toh repaint chup-chaap
        # text2music ban jayega (poora redraw = hit-trial) —
        # shift ki tarah fail-loud, quota jalne se pehle ruko.
        for _f in ("task_type", "src_audio",
                   "repainting_start", "repainting_end"):
            if _f not in fields:
                raise RuntimeError(
                    f"upstream GenerationParams mein {_f} field "
                    "nahi mila — repaint bina gaana nahi banega "
                    "(kaat-jod/redraw dono band hain)")
        if not src_audio_path or not os.path.isfile(
                src_audio_path):
            raise RuntimeError(
                "repaint src_audio file kernel par nahi mili")
        kwargs["task_type"] = "repaint"
        kwargs["src_audio"] = src_audio_path
        kwargs["repainting_start"] = float(
            job["repainting_start"])
        kwargs["repainting_end"] = float(job["repainting_end"])
        if "instruction" in fields and job.get("instruction"):
            kwargs["instruction"] = job["instruction"]
    elif "task_type" in fields:
        kwargs["task_type"] = "text2music"
    for name, value in (("use_cot_language", False),
                        ("use_cot_metas", True),
                        ("timesignature", "4"),
                        ("lm_cfg_scale", 2.0),
                        ("guidance_scale", 1.0)):
        if name in fields:
            kwargs[name] = value
    return params_cls(**kwargs)


def validate_audio_file(path):
    """Bani file asal audio hai ya khaali/silent/NaN — kernel ke
    andar hi parkho. Pehle sirf file-maujoodgi + success flag tha:
    silent ya NaN-latent wala take bhi audio-ready bankar zip mein
    jata tha, quota jala aur wajah downstream QA tak chhupi rehti
    thi. WAV ko stdlib RIFF parse se jaancho (soundfile par
    nirbhar nahi); flac/mp3 decode yahan nahi hota, un par
    {'checked': False} lautata hai aur downstream QA hi kasauti hai.
    Lautata hai dict; kharab ho toh ValueError wajah ke saath."""
    import array as _array
    import math as _math
    import struct as _struct
    if not path.lower().endswith(".wav"):
        return {"checked": False, "format": os.path.splitext(path)[1]}
    with open(path, "rb") as f:
        blob = f.read()
    if len(blob) < 44 or blob[:4] != b"RIFF" or blob[8:12] != b"WAVE":
        raise ValueError("wav header kharab hai (RIFF/WAVE nahi mila)")
    fmt = None
    data = None
    pos = 12
    while pos + 8 <= len(blob):
        chunk_id = blob[pos:pos + 4]
        size = _struct.unpack_from("<I", blob, pos + 4)[0]
        body = blob[pos + 8:pos + 8 + size]
        if chunk_id == b"fmt " and len(body) >= 16:
            fmt = _struct.unpack_from("<HHIIHH", body, 0)
        elif chunk_id == b"data":
            data = body
            break
        pos += 8 + size + (size % 2)
    if fmt is None or data is None:
        raise ValueError("wav mein fmt/data chunk nahi mila")
    audio_format, channels, sample_rate, _br, _ba, bits = fmt
    if channels < 1 or sample_rate < 8000 or bits not in (16, 24, 32):
        raise ValueError(
            f"wav fmt ajeeb hai: channels={channels} "
            f"sample_rate={sample_rate} bits={bits}")
    frame_bytes = channels * (bits // 8)
    frames = len(data) // frame_bytes
    seconds = frames / float(sample_rate)
    if seconds < 9.0:
        raise ValueError(
            f"audio sirf {seconds:.1f}s hai, documented seema "
            "10-600s — kata/khaali take audio-ready nahi hoga")
    # RMS/peak: silent (sab zero) aur NaN-latent dono pakde jayein.
    # -80 dBFS se neeche RMS = asal mein khaamoshi; dheema ballad
    # bhi isse kahin upar hota hai.
    total_sq = 0.0
    peak = 0.0
    count = 0
    if audio_format == 3 and bits == 32:  # IEEE float
        samples = _array.array("f")
        samples.frombytes(data[:frames * frame_bytes])
        for s in samples:
            if not _math.isfinite(s):
                raise ValueError(
                    "audio mein NaN/Inf sample hai — latent kharab "
                    "tha, take audio-ready nahi hoga")
            total_sq += s * s
            peak = max(peak, abs(s))
            count += 1
    elif audio_format == 1 and bits == 16:
        samples = _array.array("h")
        samples.frombytes(data[:frames * frame_bytes])
        for s in samples:
            v = s / 32768.0
            total_sq += v * v
            peak = max(peak, abs(v))
            count += 1
    elif audio_format == 1 and bits == 32:
        samples = _array.array("i")
        samples.frombytes(data[:frames * frame_bytes])
        for s in samples:
            v = s / 2147483648.0
            total_sq += v * v
            peak = max(peak, abs(v))
            count += 1
    else:
        return {"checked": False, "format": f"wav-{audio_format}-{bits}",
                "seconds": round(seconds, 2),
                "sample_rate": sample_rate, "channels": channels}
    rms = _math.sqrt(total_sq / count) if count else 0.0
    if rms < 1e-4 or peak <= 0.0:
        raise ValueError(
            f"audio khaamosh hai (rms={rms:.2e}, peak={peak:.2e}) — "
            "silent take audio-ready nahi hoga")
    return {"checked": True, "seconds": round(seconds, 2),
            "sample_rate": sample_rate, "channels": channels,
            "rms": round(rms, 6), "peak": round(peak, 4)}


def generate(jobs, out_dir, repo_dir, audio_format="wav", deadline=None):
    """Asal generation. Model pehli baar ~9-10GB download hoga (public,
    bina token). Har take alag folder + manifest.json mein sach status."""
    # Manifest SHURU mein hi likho: pehle manifest sirf pehle job ke
    # baad banta tha — model download/init fail ho toh manifest hi
    # nahi, notebook cell crash, kernel error, aur asal wajah kahin
    # dikhti hi nahi thi (16 Dec: "kaggle: error", jad gayab). Ab
    # har fail par wajah manifest mein milegi.
    manifest = {"route": "kaggle/colab ACE-Step-1.5 local GPU",
                "model": "acestep-v15-turbo", "status": "running",
                "model_cache": "unknown",
                "jobs": [{"id": j["id"], "status": "running",
                          "seed": j.get("seed"),
                          "lyrics_sha256": hashlib.sha256(
                              str(j.get("lyrics") or "")
                              .encode("utf-8")).hexdigest(),
                          "style": j.get("style"),
                          "bpm": j.get("bpm"),
                          "duration": j.get("duration"),
                          "steps": j.get("steps", 8),
                          "shift": j.get("shift", 3.0),
                          "thinking": j.get("thinking", True),
                          "lm_temperature": 0.7,
                          "lm_cfg_scale": 2.0,
                          "guidance_scale": 1.0,
                          "timesignature": "4",
                          "use_cot_caption": False,
                          "use_cot_language": False,
                          "use_cot_metas": True}
                         for j in jobs]}
    try:
        _write_manifest(out_dir, manifest)
    except Exception:
        pass  # manifest na bane toh bhi generation roko mat  # C49:BEST-EFFORT-WRITE
    _cwd = os.getcwd()
    try:
        return _generate_inner(jobs, out_dir, repo_dir, audio_format,
                               manifest, deadline=deadline)
    except Exception as e:
        manifest["status"] = "error"
        manifest["error"] = f"{type(e).__name__}: {e}"[:800]
        for entry in manifest["jobs"]:
            if entry.get("status") == "running":
                entry["status"] = "error"
                entry["error"] = manifest["error"]
        try:
            _write_manifest(out_dir, manifest)
        except Exception:
            pass  # C49:BEST-EFFORT-WRITE
        raise
    finally:
        # _generate_inner repo_dir mein chdir karta hai; cwd wapas
        # na aaye toh Windows par temp/repo folder delete hi nahi
        # hota (30 Dec prepush fail ki jad).
        try:
            os.chdir(_cwd)
        except OSError:
            _cwd = None  # cwd gayab ho toh aage badho


def _generate_inner(jobs, out_dir, repo_dir, audio_format, manifest,
                    deadline=None):
    info = check_env()
    if not info["gpu"]:
        raise RuntimeError("GPU nahi mila — generation shuru hi nahi "
                           "kiya (fail-fast). " + info.get("note", ""))
    manifest["gpu"] = info["gpu"]
    # GPU gate download se PEHLE: Kaggle API enableGpu par kaun sa
    # card milega, push payload mein pakka nahi hai (P100 zamane mein
    # API default P100 tha, cc 6.0 — modern torch us par chalta hi
    # nahi). Galat card mile toh 10GB download + deps ke baad deep
    # crash ki jagah yahi saaf wajah ke saath ruko, quota bache.
    capability = _gpu_capability()
    if capability is not None:
        manifest["gpu_capability"] = list(capability)
        if tuple(capability) < (7, 5):
            raise RuntimeError(
                f"GPU {info['gpu'].get('name')} cc "
                f"{capability[0]}.{capability[1]} hai, T4 (7.5) se "
                "neeche — ACE-Step/modern torch is par nahi chalega; "
                "download se pehle roka gaya, Kaggle accelerator "
                "GPU T4 x2 pakka karo")
    _log("repo/deps jaanch shuru")
    ensure_repo(repo_dir)
    manifest["upstream_sha"] = _upstream_sha(repo_dir)
    manifest["upstream_repo"] = ACE_REPO
    cache_used = prepare_model_cache(repo_dir)
    # C21: cache hit/miss manifest/summary mein sach dikhe.
    manifest["model_cache"] = "hit" if cache_used else "miss-download"
    _log("repo/deps taiyaar, model load shuru "
         + ("(cached)" if cache_used else "(HF_HUB_DISABLE_XET=1)"))
    sys.path.insert(0, repo_dir)
    os.chdir(repo_dir)
    ensure_torchaudio_stub()  # ACE import se pehle, warna wahi girega
    from acestep.handler import AceStepHandler
    from acestep.llm_inference import LLMHandler
    from acestep.inference import (GenerationParams, GenerationConfig,
                                   generate_music)
    dit = AceStepHandler()
    _stop = threading.Event()
    threading.Thread(target=_progress_watch,
                     args=(os.path.join(repo_dir, "checkpoints"), _stop),
                     daemon=True).start()
    try:
        ok = dit.initialize_service(
            project_root=repo_dir, config_path="acestep-v15-turbo",
            device="cuda", offload_to_cpu=True, offload_dit_to_cpu=True,
            quantization=os.environ.get("ACE_QUANTIZATION") or None)
    finally:
        _stop.set()
    _log("DiT model taiyaar")
    if not _init_ok(ok):
        raise RuntimeError(f"DiT initialize fail (fail-fast, koi job "
                           f"nahi chala): {str(ok)[:300]}")
    _log("LM download/load shuru")
    llm = LLMHandler()
    lm = os.environ.get("ACE_LM_MODEL", "acestep-5Hz-lm-1.7B")
    ok = llm.initialize(checkpoint_dir=os.path.join(repo_dir, "checkpoints"),
                        lm_model_path=lm, backend="pt", device="cuda",
                        offload_to_cpu=True)
    if not _init_ok(ok):
        if os.environ.get("ACE_ALLOW_DIT_ONLY") != "true":
            raise RuntimeError(
                f"LM initialize fail (fail-fast): {str(ok)[:300]} — "
                "thinking bina gaana chahiye toh ACE_ALLOW_DIT_ONLY=true "
                "saaf taur par do")
        print("WARNING: LM initialize fail — ACE_ALLOW_DIT_ONLY=true, "
              "thinking band, DiT-only chalega")
        llm = None
    os.makedirs(out_dir, exist_ok=True)
    manifest.update(lm_model=lm if llm else None,
                    thinking_actual=bool(llm), jobs=[])
    for job in jobs:
        t0 = time.time()
        entry = {"id": job["id"], "status": "error"}
        # Deadline har job se pehle: SIGALRM ek-baari hai aur
        # upstream generate_music use nigal bhi sakta hai — uske
        # baad batch budget paar karke chalta rehta tha aur bahari
        # timeout beech-file mein kaat deta tha. Ab bache take
        # wajah ke saath error, bane take zip mein surakshit.
        if deadline is not None and time.monotonic() >= deadline:
            entry.update(
                error="deadline paar — ye take shuru hi nahi hua "
                      "(quota raksha), bane take zip mein hain",
                seconds=0.0)
            manifest["jobs"].append(entry)
            print(json.dumps(entry, ensure_ascii=False))
            _write_manifest(out_dir, manifest)
            continue
        try:
            seed = int(job["seed"])
            _src_path = None
            if job.get("task_type") == "repaint":
                _blob = base64.b64decode(
                    job["src_audio_b64"], validate=True)
                if hashlib.sha256(_blob).hexdigest() != \
                        job.get("src_audio_sha256"):
                    raise RuntimeError(
                        "repaint src audio sha mail nahi khata")
                _src_dir = os.path.join(out_dir, "src-audio")
                os.makedirs(_src_dir, exist_ok=True)
                _src_path = os.path.join(
                    _src_dir, job["id"] + "-src.mp3")
                with open(_src_path, "wb") as _fh:
                    _fh.write(_blob)
            params = build_generation_params(
                GenerationParams, job, bool(llm),
                src_audio_path=_src_path)
            cfg = GenerationConfig(batch_size=1, audio_format=audio_format,
                                   use_random_seed=(seed < 0))
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",
                                str(job["id"])):
                raise RuntimeError(f"job id surakshit nahi: {job['id']!r}")
            save_dir = os.path.join(out_dir, job["id"])
            # C19: pehle se padi stale file success nahi banegi —
            # sirf is generation mein bani/taaza file ginegi.
            _before = {}
            for _root, _d, _names in os.walk(save_dir):
                for _n in _names:
                    _p = os.path.join(_root, _n)
                    try:
                        _st = os.stat(_p)
                        _before[_p] = (_st.st_size, _st.st_mtime_ns)
                    except OSError:
                        pass  # C49:STAT-GUARD
            result = generate_music(dit, llm, params, cfg, save_dir=save_dir)
            files = []
            for root, _d, names in os.walk(save_dir):
                for n in names:
                    if n.lower().endswith((".wav", ".mp3", ".flac")):
                        p = os.path.join(root, n)
                        try:
                            _st = os.stat(p)
                        except OSError:
                            continue
                        if _before.get(p) == (_st.st_size,
                                              _st.st_mtime_ns):
                            continue  # stale, is run ki nahi
                        rel = os.path.relpath(p, out_dir)
                        _h = hashlib.sha256()
                        with open(p, "rb") as _fh:
                            for _chunk in iter(
                                    lambda: _fh.read(1 << 20), b""):
                                _h.update(_chunk)
                        files.append({
                            "file": rel.replace(os.sep, "/"),
                            "bytes": os.path.getsize(p),
                            "sha256": _h.hexdigest()})
            if not getattr(result, "success", bool(files)) or not files:
                raise RuntimeError(
                    f"generate_music success={getattr(result, 'success', '?')} "
                    f"files={len(files)} error="
                    f"{getattr(result, 'error', '')!r:.300}")
            # Bani file asal audio parkho: silent/NaN/kata take
            # audio-ready nahi banega, wajah yahi manifest mein.
            audio_checks = []
            for _f in files:
                _check = validate_audio_file(
                    os.path.join(out_dir, _f["file"]))
                _check["file"] = _f["file"]
                audio_checks.append(_check)
            entry.update(status="audio-ready", files=files,
                         seed=seed,
                         lyrics_sha256=hashlib.sha256(
                             str(job["lyrics"]).encode("utf-8")
                         ).hexdigest(),
                         style=job["style"], bpm=int(job["bpm"]),
                         duration=int(job["duration"]),
                         steps=int(job.get("steps", 8)),
                         shift=float(job.get("shift", 3.0)),
                         thinking=bool(job["thinking"]) and bool(llm),
                         lm_temperature=0.7, lm_cfg_scale=2.0,
                         guidance_scale=1.0, timesignature="4",
                         use_cot_caption=False,
                         use_cot_language=False, use_cot_metas=True,
                         task_type=job.get("task_type",
                                           "text2music"),
                         repainting_start=job.get(
                             "repainting_start"),
                         repainting_end=job.get(
                             "repainting_end"),
                         src_audio_sha256=job.get(
                             "src_audio_sha256"),
                         audio_checks=audio_checks,
                         seconds=round(time.time() - t0, 1))
        except Exception as e:
            entry.update(error=f"{type(e).__name__}: {e}"[:800],
                         seconds=round(time.time() - t0, 1))
        manifest["jobs"].append(entry)
        print(json.dumps(entry, ensure_ascii=False))
        _write_manifest(out_dir, manifest)
    manifest["status"] = ("audio-ready" if manifest["jobs"] and all(
        j.get("status") == "audio-ready" for j in manifest["jobs"])
        else "error")
    _write_manifest(out_dir, manifest)
    return manifest


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--jobs", help="jobs JSON file (na ho toh default take)")
    ap.add_argument("--out", default=None, help="output folder")
    ap.add_argument("--repo-dir", default=None, help="ACE-Step-1.5 clone jagah")
    ap.add_argument("--format", default="wav", choices=["wav", "mp3", "flac"])
    ap.add_argument("--dry-run", action="store_true",
                    help="sirf jobs jaancho, GPU/network bilkul nahi")
    ap.add_argument("--check", action="store_true",
                    help="GPU/environment jaanch, generation nahi")
    ap.add_argument("--max-seconds", type=int,
                    default=MAX_SECONDS_DEFAULT,
                    help="hard timeout (quota raksha); 0 = band nahi")
    a = ap.parse_args(argv)
    jobs = load_jobs(a.jobs)
    if a.dry_run:
        print(json.dumps({"status": "dry-run", "jobs": jobs},
                         ensure_ascii=False, indent=2))
        return 0
    if a.check:
        print(json.dumps(check_env(), ensure_ascii=False, indent=2))
        return 0
    info = check_env()
    print(json.dumps(info, ensure_ascii=False, indent=2))
    if not info["gpu"]:
        print("GPU bina generation nahi hoga. Upar wala note padho.",
              file=sys.stderr)
        return 2
    old = arm_timeout(a.max_seconds)
    deadline = (time.monotonic() + a.max_seconds
                if a.max_seconds and a.max_seconds > 0 else None)
    try:
        manifest = generate(jobs, a.out or default_out(),
                            a.repo_dir or default_repo_dir(), a.format,
                            deadline=deadline)
    except GenerationTimeout as e:
        print(str(e), file=sys.stderr)
        return 3
    finally:
        disarm_timeout(old)
    ready = [j for j in manifest["jobs"] if j["status"] == "audio-ready"]
    print(f"audio-ready: {len(ready)}/{len(jobs)}")
    return 0 if len(ready) == len(jobs) else 1


if __name__ == "__main__":
    sys.exit(main())
