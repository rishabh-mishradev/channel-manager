import os, socket, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
# network guard
_orig = socket.socket.connect
def _blocked(self, *a, **k): raise AssertionError("network call!")
socket.socket.connect = _blocked

from song_media_acceptance import accept_song_long, accept_song_teaser, accept_song_master_audio, _sha256_file
from song_asset_linkage import register_song_package

tmp = tempfile.mkdtemp()
def ff(args, out):
    subprocess.run(["ffmpeg","-v","error","-y"]+args+[out], check=True)
    return out

# fixtures: long 1920x1080 6s tone+testsrc, teaser 1080x1920 5s, master mp3 6s, black long, silent teaser
long_p = ff(["-f","lavfi","-i","testsrc2=size=1920x1080:rate=24:duration=6",
             "-f","lavfi","-i","sine=frequency=440:duration=6",
             "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-shortest"], tmp+"/long.mp4")
teaser_p = ff(["-f","lavfi","-i","testsrc2=size=1080x1920:rate=24:duration=5",
               "-f","lavfi","-i","sine=frequency=550:duration=5",
               "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-shortest"], tmp+"/teaser.mp4")
master_p = ff(["-f","lavfi","-i","sine=frequency=660:duration=6","-c:a","libmp3lame"], tmp+"/master.mp3")
black_p = ff(["-f","lavfi","-i","color=black:size=1920x1080:rate=24:duration=6",
              "-f","lavfi","-i","sine=frequency=440:duration=6",
              "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-shortest"], tmp+"/black.mp4")
silent_p = ff(["-f","lavfi","-i","testsrc2=size=1080x1920:rate=24:duration=5",
               "-f","lavfi","-i","anullsrc=r=44100:cl=stereo",
               "-t","5","-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac"], tmp+"/silent.mp4")
visual_p = ff(["-f","lavfi","-i","testsrc2=size=1080x1920:rate=24:duration=2",
               "-frames:v","1"], tmp+"/visual.png")

n = 0
def check(name, cond):
    global n; n += 1
    print(("PASS" if cond else "FAIL"), name)
    assert cond, name

r = accept_song_long(long_p); check("long accepted", r["ok"] and r["status"]=="ACCEPTED" and r["sha256"]==_sha256_file(long_p))
r = accept_song_teaser(teaser_p); check("teaser accepted", r["ok"])
r = accept_song_master_audio(master_p); check("master accepted", r["ok"])
r = accept_song_long(black_p); check("black long rejected", not r["ok"] and any("black" in p or "luma" in p for p in r["problems"]))
r = accept_song_teaser(silent_p); check("silent teaser rejected", not r["ok"])
r = accept_song_long(teaser_p); check("wrong dims rejected", not r["ok"])
r = accept_song_master_audio(tmp+"/nope.mp3"); check("missing blocked", not r["ok"] and r["status"]=="BLOCKED")

def asset(p): return {"path":p,"sha256":_sha256_file(p),"source":"test","rights":"owner"}
state = {"assetRegistry": []}
r = register_song_package(state, song_master_id="snap-song-2026-W51", job_id="job1",
    master_audio=asset(master_p), long_video=asset(long_p), teaser_video=asset(teaser_p),
    visual_assets=[asset(visual_p)])
check("package registered", r["ok"] and len(r["registered"])==4 and len(state["assetRegistry"])==4)
check("linkage audio_sha", all(e.get("audio_sha")==_sha256_file(master_p) for e in state["assetRegistry"]))
check("no None thumbnail", all(e.get("thumbnail_sha")!="None" for e in state["assetRegistry"]))

# idempotent same job
r = register_song_package(state, song_master_id="snap-song-2026-W51", job_id="job1",
    master_audio=asset(master_p), long_video=asset(long_p), teaser_video=asset(teaser_p),
    visual_assets=[asset(visual_p)])
check("same job idempotent", r["ok"] and len(state["assetRegistry"])==4)

# dusra job same file = blocked, aadha register nahi
state2 = {"assetRegistry": list(state["assetRegistry"])}
r = register_song_package(state2, song_master_id="snap-song-2026-W52", job_id="job2",
    master_audio=asset(master_p), long_video=asset(long_p), teaser_video=asset(teaser_p),
    visual_assets=[])
check("dusra job blocked", not r["ok"] and len(state2["assetRegistry"])==4)

# jhootha sha
bad = asset(long_p); bad["sha256"] = "sha256-" + "0"*64
state3 = {"assetRegistry": []}
r = register_song_package(state3, song_master_id="m", job_id="j",
    master_audio=asset(master_p), long_video=bad, teaser_video=asset(teaser_p), visual_assets=[])
check("jhootha sha blocked, kuch register nahi", not r["ok"] and state3["assetRegistry"]==[])

# same sha long==teaser
state4 = {"assetRegistry": []}
r = register_song_package(state4, song_master_id="m", job_id="j",
    master_audio=asset(master_p), long_video=asset(long_p), teaser_video=asset(long_p), visual_assets=[])
check("same sha pair blocked", not r["ok"] and state4["assetRegistry"]==[])

print(f"ALL {n}/{n} PASS")
