"""Teen bachi kamiyan jad-fix (22 Dec 2026), offline only.

1) RamTech/bakchodi fallback mix-combo: 6 script se zyada unique,
   retry (novelty_variation) naya script, history line wala combo
   skip (sakht kasauti barkarar).
2) Gaana deadline/pre-phase: gaana pending + 20 min paar par
   non-proof pre-phase skip; gaana na ho ya samay kam ho toh nahi.
3) Snap per-line regen: _regen_line_ids sirf fail line force kare,
   pass line cached; bina list global regen barkarar.
Chalao: PYTHONPATH=pipeline python pipeline/tests/test_teen_fix_22dec.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import nightly_run as nr  # noqa: E402
import reel_factory as rf  # noqa: E402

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


def _script(kind, nv, history=None):
    job = {"id": f"{kind}-reels-2026-W52-0", "kind": kind,
           "channel": "ramtech" if kind == "ramtech" else "snap",
           "topic": "cafe QR menu", "occupation": "cafe",
           "service": "QR menu", "novelty_variation": nv}
    return rf.script_lines(job, history=history)[0]


# 1) mix-combo: 12 retry par 6 fixed script se zyada unique
for _kind in ("ramtech", "bakchodi"):
    _scripts = {tuple(_script(_kind, _nv)) for _nv in range(12)}
    chk(f"1 {_kind} mix-combo unique >6", len(_scripts) > 6,
        len(_scripts))

# 1b) history mein ek line ho toh woh line naye script mein nahi
_first = _script("ramtech", 0)
_hist_line = _first[2]
_second = _script("ramtech", 0, history=[_hist_line])
chk("1b history line skip sakht", _hist_line not in _second,
    (_hist_line, _second))

# 2) gaana pending pehchan + pre-phase skip kasauti
_env_song = {"ENSURE_REEL_JOB": "true", "ACE_LYRICS": "line ek|line do"}
chk("2a ACE_LYRICS se gaana pending",
    nr._song_pending({}, _env_song) is True)
chk("2b queued song state se pending",
    nr._song_pending({"posts": [{"id": "snap-song-2026-W52",
                                 "generation_status": "queued"}]},
                     {}) is True)
chk("2c done song pending nahi",
    nr._song_pending({"posts": [{"id": "snap-song-2026-W52",
                                 "generation_status": "done"}]},
                     {}) is False)
_old = time.monotonic() - 21 * 60
chk("2d 21 min + gaana = skip",
    nr._prephase_skip({}, _env_song, _old) is True)
chk("2e 21 min bina gaana = skip nahi",
    nr._prephase_skip({}, {}, _old) is False)
chk("2f 5 min + gaana = skip nahi",
    nr._prephase_skip({}, _env_song,
                      time.monotonic() - 5 * 60) is False)

# 3) per-line regen: backgrounds source mein kasauti wired hai
_src = open(os.path.join(os.path.dirname(__file__), "..",
                         "reel_factory.py"), encoding="utf-8").read()
chk("3a _regen_line_ids backgrounds mein",
    "_regen_set" in _src and "_line_force" in _src)
_gsrc = open(os.path.join(os.path.dirname(__file__), "..",
                          "generation_jobs.py"), encoding="utf-8").read()
chk("3b fail-line chunaav + whitelist",
    'job["_regen_line_ids"] = sorted(_fail_ids)' in _gsrc
    and '"_regen_line_ids",' in _gsrc)
# B25 naya sach: saari line fail par bhi per-line regen, review
# saaf nahi (oscillation band) — sakhti wahi, kharcha kam.
chk("3c saari fail per-line, review saaf nahi",
    "0 < len(_fail_ids) <= _n_lines" in _gsrc
    and 'job["visual_reviews"] = []' not in _gsrc)

print(f"\n{PASS} PASS, {len(FAIL)} FAIL")
sys.exit(1 if FAIL else 0)
