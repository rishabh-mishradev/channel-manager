"""Shared last-60 novelty registry — check/record ek hi canonical sig."""
import hashlib, re, unicodedata
def _canon(v):
    v=unicodedata.normalize("NFKC",str(v)).lower()
    return re.sub(r"[^\w]+"," ",v,flags=re.UNICODE).strip()
CHANNELS=("snap","editing","ramtech"); COOLDOWN=60
def _sig(v): return hashlib.sha256(_canon(v).encode()).hexdigest()[:16]
def candidate(script="",visual="",audio="",hook=""):
    return {k:_sig(v) for k,v in (("script",script),("visual",visual),("audio",audio),("hook",hook)) if _canon(v)}
def gate(state,channel,script="",visual="",audio="",hook=""):
    if channel not in CHANNELS:
        return {"ok":False,"status":"blocked","wajah":f"channel galat: {channel}"}
    filled=candidate(script,visual,audio,hook)
    if not filled:
        return {"ok":False,"status":"blocked","wajah":"NOVELTY_CHECK_BLOCKED — kuch jaanchne ko nahi"}
    if not isinstance(state,dict) or not isinstance(state.get("noveltyLedger"),list):
        return {"ok":False,"status":"blocked","wajah":"NOVELTY_CHECK_BLOCKED — novelty ledger nahi mila / padha nahi gaya"}
    if any(not isinstance(e,dict) for e in state["noveltyLedger"]):
        return {"ok":False,"status":"blocked","wajah":"NOVELTY_CHECK_BLOCKED — ledger kharab hai"}
    led=[e for e in state["noveltyLedger"] if e.get("channel")==channel][-COOLDOWN:]
    for e in led:
        if any(e.get(k+"_sig")==v for k,v in filled.items()):
            return {"ok":False,"status":"blocked","wajah":"last-60 novelty repeat","sig":filled}
    return {"ok":True,"sig":filled}
def record(state,channel,job_id="",**kw):
    r=gate(state,channel,**kw)
    if not r["ok"]: return r
    led=state["noveltyLedger"]
    if job_id and any(e.get("job_id")==job_id and e.get("channel")==channel for e in led):
        return {**r,"duplicate":True}  # ramtech double-ledger band: ek job ek entry
    led.append({"channel":channel,"job_id":job_id,**{k+"_sig":v for k,v in r["sig"].items()}})
    del led[:-2000]
    return r
