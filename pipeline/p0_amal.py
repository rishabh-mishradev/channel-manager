"""ChatGPT P0 amal (14 Dec): ek jagah pakke niyam.
- Long gaana 16:9 YouTube, IG teaser alag 9:16 (ek file dono nahi)
- Novelty ledger last-60 har channel alag
- Analytics channel-isolated (dusre channel ki row ghusegi nahi)
- Schedule ek hi source: post.scheduleDate/Time
- Visual conflict: 2D sirf snap comedy, shayari/gaana asal photo
"""
import hashlib, json
COOLDOWN=60
def song_outputs():
    return {"long":{"platform":"youtube","w":1920,"h":1080,"aspect":"16:9","kind":"song_long"},
            "teaser":{"platform":"instagram","w":1080,"h":1920,"aspect":"9:16","kind":"song_teaser","max_sec":30}}
def sig(*parts):
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:16]
def novelty_check(state,channel,script="",visual="",audio=""):
    led=[e for e in state.get("noveltyLedger",[]) if e.get("channel")==channel][-COOLDOWN:]
    cand={"script_sig":sig(script),"visual_sig":sig(visual),"audio_sig":sig(audio)}
    for e in led:
        if any(e.get(k)==v for k,v in cand.items() if script or visual or audio):
            # sirf bhare hue signature par rok
            filled=[k for k,v in (("script_sig",script),("visual_sig",visual),("audio_sig",audio)) if v]
            if any(e.get(k)==cand[k] for k in filled):
                return {"ok":False,"wajah":"last-60 novelty repeat","sig":cand}
    return {"ok":True,"sig":cand}
def novelty_record(state,channel,script="",visual="",audio="",job_id=""):
    r=novelty_check(state,channel,script,visual,audio)
    led=state.setdefault("noveltyLedger",[])
    led.append({"channel":channel,"job_id":job_id,**r["sig"]}); del led[:-2000]
    return r
def isolated_rows(rows,channel):
    return [r for r in rows if r.get("channel")==channel]
def schedule_of(post):
    """Ek schedule source — dusri jagah ki tareekh nahi chalegi."""
    return {"date":str(post.get("scheduleDate") or ""),"time":str(post.get("scheduleTime") or "19:00")}
def visual_allowed(channel,kind,mode):
    if mode in ("2d","two-character","typography"):
        return channel=="snap" and kind in ("bakchodi","comedy","reel")
    if kind in ("shayari","song","song_reel","song_long"):
        return mode in ("real-photo","shayari-photo","song-video","real")
    return True
