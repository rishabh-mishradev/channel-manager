# Nightly #17 fix: song CONFLICT adoption, photo scrim loop,
# Chotu token refresh. Mercury audit 16 Dec ke baad.
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import song_factory as sf

LYRICS = ["Abhi shok ke liye likhta hu", "Kabhi jarurat ban jayegi",
          "Aaj lafzon mein bayaan karta hoon,",
          "Kal yehi mohabbat ban jayegi"]
rec = sf.canonical_lyrics_record(LYRICS, "Gaana — Rishabh ke shabd")
wid = sf.weekly_song_id()

# 1. Purana blocked job, lyrics wahi par likhawat alag (viram/case/
#    space) -> CONFLICT nahi, queued hokar aage badhe.
old_lines = ["  abhi shok ke liye likhta hu", "Kabhi jarurat ban jayegi.",
             "Aaj lafzon mein bayaan karta hoon",
             "Kal yehi mohabbat ban jayegi"]
old_rec = sf.canonical_lyrics_record(old_lines, "Gaana — Rishabh ke shabd")
assert old_rec["display_lyrics_sha256"] != rec["display_lyrics_sha256"]
st = {"posts": [{"id": wid, "generation_status": "blocked",
                 "lyrics_id": old_rec["display_lyrics_sha256"],
                 "lyrics": "\n".join(old_lines)}],
      "generation_jobs": []}
r = sf.ensure_weekly_song_job(st, rec)
assert r["status"] != "CONFLICT", r
assert st["posts"][0]["generation_status"] == "queued", st["posts"][0]
assert st["posts"][0]["lyrics_id"] == rec["display_lyrics_sha256"]

# 2. Blocked job par naye lyrics -> adopt + queued (kabhi bana nahi).
st2 = {"posts": [{"id": wid, "generation_status": "blocked",
                  "lyrics_id": old_rec["display_lyrics_sha256"],
                  "lyrics": "koi aur purani line\ndusri line"}],
       "generation_jobs": []}
r = sf.ensure_weekly_song_job(st2, rec)
assert r["status"] != "CONFLICT", r
assert st2["posts"][0]["generation_status"] == "queued"

# 3. Done gaana alag lyrics se overwrite kabhi nahi.
st3 = {"posts": [{"id": wid, "generation_status": "done",
                  "lyrics_id": old_rec["display_lyrics_sha256"],
                  "lyrics": "koi aur purani line\ndusri line"}],
       "generation_jobs": []}
r = sf.ensure_weekly_song_job(st3, rec)
assert r["status"] == "CONFLICT", r
assert st3["posts"][0]["generation_status"] == "done"

# 4. Photo: bright safed photo + caption -> scrim badh kar contrast
#    gate asal naap par pass, photo bane.
import channel_formats as cf
from PIL import Image
buf = io.BytesIO()
Image.new("RGB", (1080, 1350), (245, 245, 245)).save(buf, "JPEG")
with tempfile.TemporaryDirectory() as td:
    src = os.path.join(td, "src.jpg")
    open(src, "wb").write(buf.getvalue())
    out = cf.render_photo_post(src, "Mohabbat ban jayegi", "editing", td)
    assert out["status"] == "ok", out
    assert out["contrast_ratio"] >= 4.5, out
    assert os.path.exists(out["output_path"])

# 5. Chotu: app ensureToken + 401 force-refresh retry use kare,
#    dono copy ek jaise.
base = os.path.join(os.path.dirname(__file__), "..", "..")
a = open(os.path.join(base, "app.js"), encoding="utf-8").read()
d = open(os.path.join(base, "deploy", "app.js"), encoding="utf-8").read()
assert a == d
assert "ensureToken(force)" in a and "_askBackend(true)" in a

print("test_nightly17_fix_16dec PASS")
