import os, sys, datetime, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import ramtech_p0 as rp
def _png():
    # asal PNG fixture — .py file screenshot nahi mani jayegi (magic bytes gate)
    fd, path = tempfile.mkstemp(suffix=".png")
    with os.fdopen(fd, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 20)
    return path
def main():
    shot = _png()
    # 72 claim
    assert not rp.CLAIM_72.search(rp.strip_72_claim("72 ghante mein site live"))
    src = open(os.path.join(os.path.dirname(__file__),"..","reel_factory.py"),encoding="utf-8").read()
    assert "72 ghante" not in src
    # mockup HOLD concept alag
    g = rp.gate({"channel":"ramtech","title":"Cafe demo"})
    assert not g["ok"] and g["status"]=="hold", g
    assert rp.gate({"channel":"ramtech","title":"Cafe","real_demo":True,"screenshot":shot})["ok"]
    # privacy gate
    g = rp.gate({"channel":"ramtech","title":"call 9876543210","real_demo":True})
    assert not g["ok"] and "phone" in g["wajah"], g
    # Defect3: privacy_masked flag akela kaafi nahi, asal PII = blocked
    assert not rp.gate({"channel":"ramtech","title":"call 9876543210","real_demo":True,"privacy_masked":True})["ok"]
    assert rp.gate({"channel":"ramtech","title":rp.mask_text("call 9876543210"),"real_demo":True,"privacy_masked":True,"screenshot":shot})["ok"]
    assert "9876543210" not in rp.mask_text("call 9876543210 a@b.com")
    # 72 gate
    assert not rp.gate({"channel":"ramtech","title":"72 ghante mein live","real_demo":True})["ok"]
    # last60 ledger
    st={}
    for i in range(60):
        assert rp.ledger_check(st, topic=f"t{i}", hook=f"h{i}", demo=f"d{i}", cta=f"c{i}")["ok"]
        rp.ledger_record(st, topic=f"t{i}", hook=f"h{i}", demo=f"d{i}", cta=f"c{i}")
    assert not rp.ledger_check(st, topic="t59")["ok"]
    assert rp.ledger_check(st, topic="naya")["ok"]
    # weekly 6 seed, duplicate nahi, sab HOLD concept
    st={"posts":[]}; seeded=rp.weekly_seed(st, datetime.date(2026,12,14))
    assert len(seeded)==2  # din-wise: aaj ka topic x 2 platform (16 Dec)
    assert rp.weekly_seed(st, datetime.date(2026,12,14))==[]  # duplicate seed nahi
    assert all(p["generation_status"]=="hold" and p["concept_only"] for p in st["posts"])
    assert len({p["topic"] for p in st["posts"]})==1
    # approval fingerprint
    p={"title":"x","script":"s","media_url":"https://m/v.mp4"}
    p["approval_fingerprint"]=rp.approval_fingerprint(p, b"video-bytes")
    assert p["approval_fingerprint"].startswith("sha256-")
    assert rp.approval_valid(p, b"video-bytes")["ok"]
    assert not rp.approval_valid(p, b"badla")["ok"]
    p["script"]="badla"; assert not rp.approval_valid(p, b"video-bytes")["ok"]
    print("test_ramtech_p0 PASS")
if __name__=="__main__": main()
