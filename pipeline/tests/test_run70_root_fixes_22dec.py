"""Run #70 root fixes (22 Dec 2026), offline only.

1) Markdown script: **Audio:**/**Audio/Voiceover:** asal spoken lines,
   Visuals/headings/direction drop.
2) Fenced JSON with raw newline inside quoted key / trailing prose parses.
3) Cloudflare OpenAI chat.completion envelope (choices[0].message.content)
   se verdict text nikalti hai.
4) Editing vision prompt format-name label pill (Hanle Milky Way etc.)
   ko overlay bata kar ignore karta hai; har FrameWala format ka apna
   real-life scene prompt hai.
5) Old-week orphan/preview-marker audio naye candidate ko nahi rokte;
   published/media/READY hard block waise hi. Rich 32-band candidate
   purani 8-band voiceover entry se compare nahi hota; rich vs rich
   content-level similarity alag script ko alag rakhti hai.
6) Gemini 503/transient bounded retry; 429 quota no retry.
7) active_vision_routes transient-dead route ko alive provider ke
   saath bhi chain mein rakhta hai.
8) pass-2 queued deadline row pass-1 blocked wajah ko dabata nahi.

Chalao: PYTHONPATH=pipeline python pipeline/tests/test_run70_root_fixes_22dec.py
"""
import io
import json
import os
import sys
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import audio_novelty as an  # noqa: E402
import nightly_run as nr  # noqa: E402
import reel_factory as rf  # noqa: E402
import vision_models as vm  # noqa: E402

PASS = 0
FAIL = []


def chk(name, cond, extra=""):
    global PASS
    if cond:
        PASS += 1
        print("PASS", name)
    else:
        FAIL.append(name)
        print("FAIL", name, extra)


# 1) Markdown script extraction
SCRIPT = """### **Reel Script: Hanle Milky Way**
**Hook Line:** Hanle ka aasmaan
**Body (3 lines):**
* **Audio/Voiceover:** Naram, polite, dil se aur halki muskurahat ke sath.
* **Audio/Voiceover:** *"Hanle ka aasmaan, taare bhare."*
**Visuals (Har line ke sath):**
* **Visual:** Ek real night sky photo, Milky Way saaf.
* **Audio:** "Milky Way saaf dikhi."
* **CTA:** "Apni photo bhejo."
"""
out = rf.clean_script_lines(SCRIPT)
chk("1 markdown Audio/Voiceover spoken lines extracted",
    len(out) == 3 and out[0].startswith("Hanle ka aasmaan"),
    out)
chk("1b visual/heading/direction lines dropped",
    all(("Visual" not in x and "Naram" not in x and "Hook" not in x)
        for x in out), out)
chk("1c audio and cta spoken retained",
    any("Milky Way saaf dikhi" in x for x in out)
    and any("Apni photo bhejo" in x for x in out), out)

# 2) Fenced JSON with raw newline key + trailing prose
GOOD = {
    "subject_match": True, "photorealistic": True, "detail_ok": True,
    "natural_appearance": True, "anatomy_ok": True, "text_free": True,
    "face_status": "not_present", "reason": "real night sky",
}
RAW = json.dumps(GOOD).replace('"anatomy_ok"', '"anatomy_ok\n"')
VERDICT_TEXT = "Yahan verdict hai:\n```json\n" + RAW + "\n```\nDhanyavaad!"
v = rf._parse_vision_verdict(VERDICT_TEXT)
chk("2 fenced raw-newline key JSON parses",
    isinstance(v, dict) and v.get("anatomy_ok") is True
    and v.get("text_free") is True, v)

# 3) Cloudflare OpenAI envelope extraction
CF_ENVELOPE = {
    "id": "chatcmpl-1",
    "choices": [{"message": {"role": "assistant",
                             "content": "```json\n" + json.dumps(GOOD)
                             + "\n```"}}],
}
txt = rf._extract_provider_text(CF_ENVELOPE)
chk("3 openai envelope message content extracted",
    isinstance(txt, str) and txt.lstrip().startswith("```json")
    and "subject_match" in txt, txt)

env_cf = {"CLOUDFLARE_ACCOUNT_ID": "acct",
          "CLOUDFLARE_API_TOKEN": "tok"}
cf_calls = []


def cf_opener(req, timeout):
    cf_calls.append(req.full_url)
    return {"success": True, "result": CF_ENVELOPE}


cv, cwhy = rf._cloudflare_vision_review_one(
    "aW1n", "real night sky", "editing", env_cf, cf_opener)
chk("3b cloudflare review one parses envelope verdict",
    isinstance(cv, dict) and cv.get("subject_match") is True
    and cwhy == "" and len(cf_calls) == 1, (cv, cwhy, cf_calls))

# 4) Editing prompt + per-format scene mapping
eprompt = rf._vision_prompt("Hanle ka aasmaan, taare bhare", "editing")
chk("4 editing prompt whitelists format-name label pill",
    "format-name label pill" in eprompt
    and "Hanle Milky Way" in eprompt and "BEFORE" in eprompt,
    eprompt[:400])
chk("4b all FrameWala formats have explicit scene",
    set(rf.FRAMEWALA_FORMAT_LINES)
    == set(rf.FRAMEWALA_FORMAT_SCENES), (
        set(rf.FRAMEWALA_FORMAT_LINES) ^ set(rf.FRAMEWALA_FORMAT_SCENES)))
hscene = rf.FRAMEWALA_FORMAT_SCENES.get("hanle_milky_way", "")
chk("4c hanle scene is night sky Milky Way, not generic",
    "Hanle" in hscene and "Milky Way" in hscene
    and "night-sky" in hscene and "lesson" not in hscene.lower(), hscene)

# 5) Audio: rich 32-band validation/separation + legacy voiceover skip
def _legacy_fp(n=8):
    return {
        "kind": "audio", "version": an.FP_VERSION,
        "duration_sec": round((n - 1) * 0.25 + 0.5, 3),
        "tokens": [[(i + j * 3) % an.QUANT_LEVELS
                    for j in range(an.NUM_BANDS)] for i in range(n)],
    }


def _rich_fp(shift=1, n=24):
    toks = [[(i * 5 + j * 3 + shift) % an.QUANT_LEVELS_V2
             for j in range(an.NUM_BANDS_V2)] for i in range(n)]
    leg = [[(i + j * 3) % an.QUANT_LEVELS
            for j in range(an.NUM_BANDS)] for i in range(n)]
    return {
        "kind": "audio", "version": an.FP_VERSION,
        "duration_sec": round((n - 1) * 0.25 + 0.5, 3),
        "tokens": toks, "legacy_tokens": leg,
    }


rich_a, rich_b = _rich_fp(1), _rich_fp(9)
chk("5 rich 32-band fp valid", an._valid_fp(rich_a) is True)
chk("5b rich same fp similarity 1", an.similarity(rich_a, rich_a) >= 0.99)
chk("5c rich different content similarity low",
    an.similarity(rich_a, rich_b) < 0.5,
    an.similarity(rich_a, rich_b))

st_legacy = {
    "generation_jobs": [{"id": "snap-song-2026-W52", "post_id": "",
                         "generation_status": "queued",
                         "status": "MAKING"}],
    "posts": [],
    "mediaFingerprints": [{
        "kind": "audio", "job_id": "snap-song-2026-W52",
        "post_id": "snap-song-2026-W52", "channel": "snap",
        "role": "voiceover", "fp": _legacy_fp(40)}],
}
res_leg = an.check_and_register(
    st_legacy, rich_a, "snap-editing-2026-W52", "snap", "voiceover")
chk("5d rich candidate skips legacy voiceover entry",
    res_leg.get("ok") is True, res_leg)

# old-week orphan audio does not block legacy candidate
orphan_state = {"generation_jobs": [], "posts": [],
                "mediaFingerprints": [{
                    "kind": "audio", "job_id": "snap-song-2026-W51",
                    "post_id": "snap-song-2026-W51", "channel": "snap",
                    "role": "voiceover", "fp": _legacy_fp(40)}]}
res_orph = an.check_and_register(
    orphan_state, _legacy_fp(40), "editing-2026-W52-1",
    "snap", "voiceover")
chk("5e old-week orphan audio entry does not block",
    res_orph.get("ok") is True, res_orph)

# old-week preview-only pending copy does not block; published still does
old_id = "snap-song-2026-W51"
preview_state = {
    "generation_jobs": [{
        "id": old_id, "post_id": old_id, "channel": "snap",
        "kind": "song_master", "generation_kind": "song_reel",
        "reel_kind": "song", "seed_placeholder": False,
        "generation_status": "waiting", "status": "MAKING",
        "preview_only": True, "approval_pending": True,
        "song_wait_status": "", "generation_lifecycle": ""}],
    "posts": [],
    "mediaFingerprints": [{
        "kind": "audio", "job_id": old_id, "post_id": old_id,
        "channel": "snap", "role": "voiceover",
        "fp": _legacy_fp(40)}],
}
chk("5f old-week preview pending copy stale",
    an._stale_entry_skip(preview_state, preview_state["mediaFingerprints"][0],
                         {}, "editing-2026-W52-1") is True)
pub_state = json.loads(json.dumps(preview_state))
pub_state["generation_jobs"][0]["published_url"] = "https://youtube.example/x"
chk("5g old-week published audio still hard-block",
    an._stale_entry_skip(pub_state, pub_state["mediaFingerprints"][0],
                         {}, "editing-2026-W52-1") is False)

# 6) Gemini transient retry vs hard quota
def http_err(code, body=b'{"error":"high demand"}'):
    return urllib.error.HTTPError(
        "https://example.invalid", code, "err", None, io.BytesIO(body))


env_g = {"GEMINI_API_KEY": "k", "VISION_TRANSIENT_RETRIES": "1"}
g_calls = []


def transient_opener(req, timeout):
    g_calls.append(req.full_url)
    if len(g_calls) == 1:
        raise http_err(503, b'{"error":"high demand"}')
    return {"candidates": [{"content": {"parts": [
        {"text": json.dumps(GOOD)}]}}]}


gv, gwhy = rf._gemini_review_one("aW1n", "line", "song", env_g,
                                 transient_opener)
chk("6 gemini 503 retried once and succeeded",
    isinstance(gv, dict) and gwhy == "" and len(g_calls) == 2,
    (gv, gwhy, len(g_calls)))

q_calls = []


def quota_opener(req, timeout):
    q_calls.append(req.full_url)
    raise http_err(429, b'{"error":"quota exceeded"}')


qv, qwhy = rf._gemini_review_one("aW1n", "line", "song", env_g, quota_opener)
chk("6b gemini 429 hard quota not retried",
    qv is None and len(q_calls) == 1 and "429" in qwhy,
    (qv, qwhy, len(q_calls)))

# 7) active_vision_routes keeps transient-dead route with alive provider
gm = vm.gemini_review_models({})
pre = [
    {"provider": "cloudflare", "model": vm.CLOUDFLARE_VISION_MODEL_DEFAULT,
     "status": "alive"},
    {"provider": "gemini", "model": gm[0], "status": "error",
     "http": 503, "wajah": "HTTP 503 high demand"},
]
routes_active = vm.active_vision_routes(env={}, preflight_results=pre)
chk("7 transient-dead gemini route included with alive provider",
    "gemini" in routes_active and "cloudflare-vision" in routes_active,
    routes_active)

# 8) pass-2 queued row preserves pass-1 blocked reason
old_row = {"id": "snap-song-2026-W52-2",
           "generation_status": "blocked",
           "generation_error": "duplicate audio sim=0.982 job=snap-song-2026-W51"}
new_row = {"id": "snap-song-2026-W52-2", "generation_status": "queued",
           "generation_error": "deadline skip: 45m"}
merged = nr._merge_pass2_rows([old_row], [new_row])
merr = str(merged[0].get("generation_error") or "")
chk("8 queued pass2 row carries pass1 blocked wajah",
    "duplicate audio sim=0.982" in merr and "deadline skip" in merr,
    merr)

print("PASS", PASS, "FAIL", len(FAIL), FAIL)
sys.exit(1 if FAIL else 0)
