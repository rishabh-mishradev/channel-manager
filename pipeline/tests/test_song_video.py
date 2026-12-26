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
assert "song_reel" in app  # naya frontend: Gaana kind -> song_reel queue
print("song-video PASS")

# Run #10: song_reel seed system se + MP4 fallback
import nightly_run as nr
st={"posts":[],"generation_jobs":[]}
_env={"ENSURE_REEL_JOB":"true","ACE_LYRICS":"|".join(nr.SONG_LYRICS)}
r=nr.ensure_song_reel_job(st,_env)
assert r["seeded"] and st["posts"][0]["generation_kind"]=="song_reel"
assert st["posts"][0]["id"].startswith("snap-song-")
assert st["posts"][0]["lyrics"].splitlines()[0]=="Abhi shok ke liye likhta hu"
assert nr.ensure_song_reel_job(st,_env)["seeded"] is False
st["posts"][0]["generation_status"]="blocked"
assert nr.ensure_song_reel_job(st,_env)["seeded"] is True
assert nr.ensure_song_reel_job({"posts":[],"generation_jobs":[]},
    {"ENSURE_REEL_JOB":"true"})["song_wait_status"]=="WAITING_FOR_LYRICS"
assert nr.ensure_song_reel_job({"posts":[]},{}) is None
# Batch22 (nightly hardening): done test reel force par bhi dobara
# seed NAHI; force sirf blocked/failed retry karta hai. Id IST date se.
st2={"posts":[{"id":"x","generation_status":"done"}],"generation_jobs":[]}
import datetime
_ist=datetime.timezone(datetime.timedelta(hours=5,minutes=30))
tid="test-reel-"+datetime.datetime.now(_ist).strftime("%Y%m%d")
_proof=[{"line_id":i,"status":"ready",
         "provider":"cloudflare-workers-ai",
         "model":"flux-2-klein-4b","sha256":"a"*64,
         "prompt_sha256":"a"*64} for i in range(4)]
st2["posts"]=[{"id":tid,"generation_status":"done",
               "photo_proof":_proof}]
assert nr.ensure_reel_job(st2,{"ENSURE_REEL_JOB":"true"})["seeded"] is False
assert nr.ensure_reel_job(st2,{"ENSURE_REEL_JOB":"true"},force=True)["seeded"] is False
st2["posts"]=[{"id":tid,"generation_status":"blocked"}]
assert nr.ensure_reel_job(st2,{"ENSURE_REEL_JOB":"true"},force=True)["seeded"] is True
# workflow ACE skip sirf done/quota par
wf=open(os.path.join(os.path.dirname(__file__),"..","..",".github","workflows","nightly.yml"),encoding="utf-8").read()
assert '"quota" in str(j.get("error")' in wf and 'ACE_ROUTE="kaggle"' in wf
print("run10-fix PASS")
