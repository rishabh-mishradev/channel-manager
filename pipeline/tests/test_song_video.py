import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import reel_factory as rf
import generation_jobs as gj

# shok shook na bane: ACE ko Devanagari
p = rf.ace_payload(rf.LYRICS)
assert "शौक" in p["lyrics"] and "shok" not in p["lyrics"]
assert "ज़रूरत" in p["lyrics"] and "मोहब्बत" in p["lyrics"]
# screen lines asal Roman hi
assert rf.LYRICS[0] == "Abhi shok ke liye likhta hu"
# Gaana video = reel job, sirf audio nahi
assert gj.job_kind({"generation_kind": "song_reel"}) == "reel"
app = open(os.path.join(os.path.dirname(__file__), "..", "..", "app.js"), encoding="utf-8").read()
assert "Gaana video banao" in app and "song_reel" in app
print("song-video PASS")
