"""Batch28 — thumbnail A/B/C variant novelty + shayari pronunciation
fail-closed. Offline, network-zero, posting locks band.
Plain: python3 pipeline/tests/test_batch28_15dec.py (fail exit 1)."""
import hashlib, os, shutil, socket, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generation_jobs as gj
import reel_factory as rf
socket.socket = lambda *a, **k: (_ for _ in ()).throw(
    AssertionError("network band hai"))

passed = failed = 0
def check(name, cond, extra=""):
    global passed, failed
    if cond:
        passed += 1; print("PASS", name)
    else:
        failed += 1; print("FAIL", name, extra)

# ---- thumbnail variants: result mein path+sha, gate sab register ----
with tempfile.TemporaryDirectory() as td:
    r = gj._run_thumbnail({"channel": "ramtech",
                           "title": "Cafe QR demo"}, td, {})
    check("thumb done", r["generation_status"] == "done", str(r)[:200])
    vars_ = r["thumbnail_variants"]
    check("variants >=2", len(vars_) >= 2, str(vars_))
    sha_ok = all(
        v["sha256"] == hashlib.sha256(
            open(v["path"], "rb").read()).hexdigest()
        and os.path.isfile(v["path"]) for v in vars_)
    check("har variant path+sha256 asal file se milta", sha_ok)
    st = {}
    g = gj._media_audio_novelty_gate(st, r, "ramtech", "job28a",
                                     "thumbnail", env={})
    check("gate ok", g.get("ok") is True, str(g))
    check("checked = saare variants", g.get("checked") == len(vars_),
          str(g))
    reg = st.get("mediaFingerprints", [])
    reg_shas = {e["fp"].get("sha256") for e in reg}
    check("registry mein har variant sha",
          reg_shas == {v["sha256"] for v in vars_}, str(reg_shas))
    # unselected variant kal main bane toh repeat pakda jaye
    unselected = next(v for v in vars_ if v["path"] != r["file"])
    r2 = {"file": unselected["path"],
          "thumbnail_variants": [dict(unselected)]}
    g2 = gj._media_audio_novelty_gate(st, r2, "ramtech", "job28b",
                                      "thumbnail", env={})
    check("unselected variant dobara main = blocked",
          g2.get("ok") is False and g2.get("status") == "blocked",
          str(g2))
    check("blocked par registry rollback",
          len(st.get("mediaFingerprints", [])) == len(reg))
    # variants list hi na ho = single-file thumbnail, main check barkarar;
    # list maujood par khaali = fail-closed
    g3 = gj._media_audio_novelty_gate(
        {}, {"file": r["file"]}, "ramtech", "job28c", "thumbnail",
        env={})
    check("single-file thumbnail main check ok",
          g3.get("ok") is True and g3.get("checked") == 1, str(g3))
    g3b = gj._media_audio_novelty_gate(
        {}, {"file": r["file"], "thumbnail_variants": []},
        "ramtech", "job28c2", "thumbnail", env={})
    check("khaali variants list = blocked", g3b.get("ok") is False)
    # jhootha sha = blocked
    bad = [dict(v) for v in vars_]
    bad[0]["sha256"] = "0" * 64
    g4 = gj._media_audio_novelty_gate(
        {}, {"file": r["file"], "thumbnail_variants": bad},
        "ramtech", "job28d", "thumbnail", env={})
    check("jhootha variant sha = blocked", g4.get("ok") is False)
    # duplicate variant letter = blocked
    dup = [dict(vars_[0]), dict(vars_[0])]
    g5 = gj._media_audio_novelty_gate(
        {}, {"file": r["file"], "thumbnail_variants": dup},
        "ramtech", "job28e", "thumbnail", env={})
    check("duplicate variant = blocked", g5.get("ok") is False)
    # main variants list mein nahi = blocked
    other = [dict(v) for v in vars_ if v["path"] != r["file"]]
    g6 = gj._media_audio_novelty_gate(
        {}, {"file": r["file"], "thumbnail_variants": other},
        "ramtech", "job28f", "thumbnail", env={})
    check("main list se bahar = blocked", g6.get("ok") is False)

# ---- shayari pronunciation: dict pura, screen barkarar, fail-closed ----
check("SHAYARI_SPOKEN har line ke liye",
      rf.pronunciation_missing(list(rf.SHAYARI)) == [])
check("spoken Devanagari, screen se alag",
      all(any("\u0900" <= c <= "\u097f" for c in rf.spoken_text(l))
          and rf.spoken_text(l) != l for l in rf.SHAYARI))
check("screen spelling barkarar",
      rf.SHAYARI[0] == "Mohabbat ka khy kasur tha jalim")
check("unknown line missing list mein",
      rf.pronunciation_missing(["Yeh line dict mein nahi hai"])
      == ["Yeh line dict mein nahi hai"])
check("non-list fail-closed",
      rf.pronunciation_missing("x") != [])
with tempfile.TemporaryDirectory() as td:
    try:
        rf.synth_voice(["Bilkul nayi shayari line"], "shayari", td)
        check("unknown shayari TTS se pehle blocked", False)
    except RuntimeError as e:
        check("unknown shayari TTS se pehle blocked",
              "needs-pronunciation-review" in str(e), str(e))
    # bakchodi azaad line par pronunciation gate nahi (fallback barkarar)
    check("bakchodi fallback barkarar",
          rf.spoken_text("kuch bhi bakchodi") == "kuch bhi bakchodi")

print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
