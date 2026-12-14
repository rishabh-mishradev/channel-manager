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
def _cm():
    try:
        import channel_manifest
    except ImportError:
        from pipeline import channel_manifest
    return channel_manifest
def novelty_check(state,channel,script="",visual="",audio="",hook=""):
    # Shared registry: ek hi gate (channel_manifest) har jagah —
    # alag signature hisaab kabhi nahi.
    return _cm().novelty_gate(state,channel,script=script,
                              visual=visual,audio=audio,hook=hook)
def novelty_record(state,channel,script="",visual="",audio="",hook="",job_id=""):
    return _cm().novelty_record(state,channel,job_id=job_id,
                                script=script,visual=visual,
                                audio=audio,hook=hook)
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
