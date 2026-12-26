# 26 Dec: gaana jad — Devanagari guard, duration shabd-floor, ghani lyrics band
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import reel_factory as rf, generation_jobs as gj, nightly_run as nr
fails=[]
def chk(n,c):
    print(("PASS " if c else "FAIL ")+n)
    if not c: fails.append(n)
# Payload pure Devanagari
p=rf.ace_payload(["अभी शौक के लिए लिखता हूँ","कभी ज़रूरत बन जाएगी"], env={})
chk("payload devanagari", "अभी शौक" in p["lyrics"] and p["vocal_language"]=="hi")
# Duration: 80 shabd ghana nahi
lines80=[" ".join(["शब्द"]*10)]*8
p80=rf.ace_payload(lines80, env={})
chk("80 shabd duration >=75", p80["duration"]>=75)
p21=rf.ace_payload(rf.LYRICS, env={})
chk("21 shabd duration 30-40", 30<=p21["duration"]<=40)
# Roman singing_lines guard: quota nahi jalega, WAITING
item={"id":"snap-song-test","channel":"snap","kind":"song",
 "lines":["Abhi shok ke liye likhta hu"],"title":"t",
 "singing_lines":["Abhi shok ke liye likhta hu"]}
out=gj._run_song(item, "/tmp", {})
chk("roman guard waiting", out.get("generation_status")=="WAITING_FOR_LYRICS" or "WAITING" in str(out.get("status")))
print(out.get("generation_status"), str(out.get("reason") or out.get("wajah"))[:120])
print("FAILURES:",fails); sys.exit(1 if fails else 0)
