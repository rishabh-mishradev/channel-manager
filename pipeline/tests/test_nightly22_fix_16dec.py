"""Nightly22: legacy self-match retry, thumbnail 4 line, caption lazmi,
lyrics line-break, worker redirect. Chalao:
python pipeline/tests/test_nightly22_fix_16dec.py"""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import novelty_integration as ni
import channel_formats as cf
import generation_jobs as gj

# 1. Wahi gaana legacy record se takraye toh retry aage (Groq tak)
orig = ni._get_manifest_gate
ni._get_manifest_gate = lambda: (lambda *a, **k: {
    "ok": False, "status": "blocked", "verdict": "EXACT_DUPLICATE",
    "wajah": "legacy signature match", "allowed": False,
    "reasons": ["legacy signature match"],
    "matched_creative_id": "snap-song-2026-W51"})
try:
    r = ni.reserve_before_generation(
        {"noveltyReservations": [], "noveltyLedger": []},
        {"script": "Abhi shok ke liye likhta hu", "title": "Gaana",
         "kind": "song_reel"}, "snap", "snap-song-2026-W51",
        "2026-12-16T00:00:00Z")
    assert r.get("ok"), r
    # Dusra job wahi legacy record takraye toh ab bhi blocked
    r2 = ni.reserve_before_generation(
        {"noveltyReservations": [], "noveltyLedger": []},
        {"script": "Abhi shok ke liye likhta hu", "title": "Gaana",
         "kind": "song_reel"}, "snap", "dusra-job",
        "2026-12-16T00:00:00Z")
    assert not r2.get("ok") and "legacy" in str(r2.get("message")), r2
finally:
    ni._get_manifest_gate = orig

# 2. Thumbnail validator 4 line pass, 5 reject (generation_jobs mel)
src = open(os.path.join(os.path.dirname(__file__), "..",
                        "generation_jobs.py"), encoding="utf-8").read()
assert "1 <= n_lines <= 4" in src
assert "lines 1-4 nahi hain" in src

# 3. Caption khaali reject; 4 line lyrics line-break ke saath pass
with tempfile.TemporaryDirectory() as td:
    from PIL import Image
    photo = os.path.join(td, "p.jpg")
    Image.new("RGB", (900, 1100), (30, 40, 60)).save(photo, "JPEG")
    r = cf.render_photo_post(photo, "   ", "ramtech", td)
    assert r["status"] == "rejected" and "khaali" in r["reason"], r
    lyrics = ("Abhi shok ke liye likhta hu\nKabhi jarurat ban jayegi\n"
              "Aaj lafzon mein bayaan karta hoon,\n"
              "Kal yehi mohabbat ban jayegi")
    r = cf.render_photo_post(photo, lyrics, "ramtech", td)
    assert r["status"] == "ok", r
    assert r["caption_lines"] == lyrics.split("\n"), r["caption_lines"]
    r = cf.render_photo_post(photo, lyrics + "\nek aur line", "ramtech", td)
    assert r["status"] == "rejected", r

# 4. Worker har fetch par redirect manual (error mode compat
# date 2026-12-15 par TypeError deta hai, nightly #24 jad)
wsrc = open(os.path.join(os.path.dirname(__file__), "..", "..",
                         "worker", "chotu-worker.js"),
            encoding="utf-8").read()
assert wsrc.count('redirect: "manual"') >= 3, wsrc.count('redirect: "manual"')
assert wsrc.count("await fetch(") == wsrc.count('redirect: "manual"')
assert 'redirect: "error"' not in wsrc

print("nightly22 fix PASS")
