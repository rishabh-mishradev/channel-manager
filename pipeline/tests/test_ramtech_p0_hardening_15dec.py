import os, sys, datetime, tempfile, struct
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import ramtech_p0 as rp

def _png_file():
    """Chhota valid PNG (magic bytes)."""
    fd, path = tempfile.mkstemp(suffix=".png")
    with os.fdopen(fd, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 20)
    return path

def main():
    # --- 72 claim: sab roop band, aam 2 din pass ---
    for line in ("72 ghante mein live", "teen din mein live", "3 days mein live",
                 "three din mein live", "72h mein live", "seventy two hours mein live",
                 "bahattar ghante mein live", "72 hours mein live"):
        assert rp.CLAIM_72.search(line), f"CLAIM_72 miss: {line}"
        assert not rp.CLAIM_72.search(rp.strip_72_claim(line)), f"strip fail: {line}"
    assert not rp.CLAIM_72.search("2 din mein website"), "false block: 2 din"
    assert not rp.CLAIM_72.search("5 ghante ka kaam"), "false block: 5 ghante"
    assert not rp.CLAIM_72.search("72 ka hisab"), "false block: 72 bina time"

    # --- mockup HOLD / asal media ---
    g = rp.gate({"channel": "ramtech", "title": "Cafe demo"})
    assert not g["ok"] and g["status"] == "hold", g
    fake = os.path.join(os.path.dirname(__file__), "..", "reel_factory.py")
    g = rp.gate({"channel": "ramtech", "title": "Cafe", "real_demo": True,
                  "screenshot": fake})
    assert not g["ok"] and g["status"] == "hold", g  # text file = not media
    g = rp.gate({"channel": "ramtech", "title": "Cafe", "real_demo": True,
                  "screenshot": "/etc/hosts"})
    assert not g["ok"] and g["status"] == "hold", g  # non-media file
    png = _png_file()
    try:
        g = rp.gate({"channel": "ramtech", "title": "Cafe", "real_demo": True,
                      "screenshot": png})
        assert g["ok"], g
        # symlink refuse
        link = png + ".link"
        os.symlink(png, link)
        g = rp.gate({"channel": "ramtech", "title": "Cafe", "real_demo": True,
                      "screenshot": link})
        assert not g["ok"] and g["status"] == "hold", g
        os.unlink(link)
        # .env naam refuse
        env = tempfile.mktemp(suffix=".env")
        with open(env, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 20)
        g = rp.gate({"channel": "ramtech", "title": "Cafe", "real_demo": True,
                      "screenshot": env})
        assert not g["ok"] and g["status"] == "hold", g
        os.unlink(env)
    finally:
        os.unlink(png)

    # --- privacy: poora item scan (keys samet, nested, unscanned fields) ---
    g = rp.gate({"channel": "ramtech", "title": "call 9876543210", "real_demo": True})
    assert not g["ok"] and "phone" in g["wajah"], g
    # 8-level nested list
    nested = [[[[[[[["9876543210"]]]]]]]]
    g = rp.gate({"channel": "ramtech", "title": nested, "real_demo": True})
    assert not g["ok"] and "phone" in g["wajah"], g
    # dict key mein phone
    g = rp.gate({"channel": "ramtech", "title": {"9876543210": "x"},
                  "real_demo": True})
    assert not g["ok"] and "phone" in g["wajah"], g
    # unscanned field notes
    g = rp.gate({"channel": "ramtech", "title": "demo", "notes": "call 9876543210",
                  "real_demo": True})
    assert not g["ok"] and "phone" in g["wajah"], g
    # IFSC / bank account
    g = rp.gate({"channel": "ramtech", "title": "IFSC SBIN0123456 account 123456789012",
                  "real_demo": True})
    assert not g["ok"] and "ifsc" in g["wajah"], g
    # mask_text bhi wahi pakde
    masked = rp.mask_text("call 9876543210 a@b.com IFSC SBIN0123456")
    assert "9876543210" not in masked and "a@b.com" not in masked
    assert "SBIN0123456" not in masked
    # privacy_masked flag akela kaafi nahi
    g = rp.gate({"channel": "ramtech", "title": "call 9876543210",
                  "real_demo": True, "privacy_masked": True})
    assert not g["ok"], g
    # Devanagari title / aam Hindi line PASS
    png2 = _png_file()
    try:
        g = rp.gate({"channel": "ramtech", "title": "कैफ़े डेमो — बढ़िया",
                      "real_demo": True, "screenshot": png2})
        assert g["ok"], g
    finally:
        os.unlink(png2)

    # --- 72 gate ---
    g = rp.gate({"channel": "ramtech", "title": "72 ghante mein live",
                  "real_demo": True})
    assert not g["ok"] and "72" in g["wajah"], g

    # --- alias fail-closed ---
    for alias in ("RamTech Labs", "ram-tech"):
        g = rp.gate({"channel": alias, "title": "demo"})
        assert not g["ok"] and g["status"] == "hold", (alias, g)  # alias par poora gate: bina screenshot HOLD
    # Ram Tech (space) canonicalizes to ramtech → full gate applied
    g = rp.gate({"channel": "Ram Tech", "title": "demo"})
    assert not g["ok"] and g["status"] == "hold", g
    # non-RamTech channels bina scan
    for alias in ("framewala", "frame wala", "snap", "other"):
        g = rp.gate({"channel": alias, "title": "call 9876543210"})
        assert g["ok"], g

    # --- last60 ledger ---
    st = {}
    for i in range(60):
        assert rp.ledger_check(st, topic=f"t{i}", hook=f"h{i}",
                               demo=f"d{i}", cta=f"c{i}")["ok"]
        rp.ledger_record(st, topic=f"t{i}", hook=f"h{i}",
                         demo=f"d{i}", cta=f"c{i}")
    assert not rp.ledger_check(st, topic="t59")["ok"]
    assert rp.ledger_check(st, topic="naya")["ok"]

    # --- weekly seed: rights NOT_VERIFIED, ledger pending, duplicate nahi ---
    st = {"posts": []}
    seeded = rp.weekly_seed(st, datetime.date(2026, 12, 14))
    assert len(seeded) == 2  # din-wise seed
    assert rp.weekly_seed(st, datetime.date(2026, 12, 14)) == []
    assert all(p["generation_status"] == "hold" and p["concept_only"] for p in st["posts"])
    assert all(p["rights"] == "NOT_VERIFIED" for p in st["posts"])
    assert all(p["ledger_ok"] == "pending" for p in st["posts"])
    assert len({p["topic"] for p in st["posts"]}) == 1

    # --- approval fingerprint ---
    p = {"title": "x", "script": "s", "media_url": "https://m/v.mp4"}
    p["approval_fingerprint"] = rp.approval_fingerprint(p, b"video-bytes")
    assert p["approval_fingerprint"].startswith("sha256-")
    assert rp.approval_valid(p, b"video-bytes")["ok"]
    assert not rp.approval_valid(p, b"badla")["ok"]
    p["script"] = "badla"
    assert not rp.approval_valid(p, b"video-bytes")["ok"]

    # --- apply-time verify fixes (15 Dec) ---
    # hyphen wala daava bhi band, aam 2 din pass
    for line in ("72-ghante mein live", "3-din mein live", "teen-din mein live"):
        assert rp.CLAIM_72.search(line), line
        assert not rp.CLAIM_72.search(rp.strip_72_claim(line)), line
    assert not rp.CLAIM_72.search("2 din mein website")
    # cyclic / bahut gehra item: RecursionError nahi, BLOCK
    cyc = []; cyc.append(cyc)
    g = rp.gate({"channel": "ramtech", "title": cyc})
    assert not g["ok"] and g["status"] == "blocked", g
    deep = "x"
    for _ in range(200):
        deep = [deep]
    g = rp.gate({"channel": "ramtech", "title": deep})
    assert not g["ok"] and g["status"] == "blocked", g
    # blank channel fail-open nahi
    assert not rp.gate({"channel": "  ", "title": "demo"})["ok"]
    # fingerprint hex / numeric metadata par bank_account false-hit nahi,
    # par asal text mein account ab bhi pakda jaye
    png3 = _png_file()
    try:
        g = rp.gate({"channel": "ramtech", "title": "Cafe demo",
                     "screenshot": png3, "views": 9876543210,
                     "approval_fingerprint": "sha256-12345678901234567890abcdef"})
        assert g["ok"], g
        g = rp.gate({"channel": "ramtech", "title": "account 123456789012",
                     "screenshot": png3})
        assert not g["ok"] and "bank_account" in g["wajah"], g
        # hardlink refuse
        hard = png3 + ".hard"
        os.link(png3, hard)
        g = rp.gate({"channel": "ramtech", "title": "Cafe", "screenshot": hard})
        assert not g["ok"] and g["status"] == "hold", g
        os.unlink(hard)
        # generic ftyp brand wala mp4 screen-record chalega
        fd, mp4 = tempfile.mkstemp(suffix=".mp4")
        with os.fdopen(fd, "wb") as f:
            f.write(b"\x00\x00\x00\x18ftypavc1" + b"\x00" * 20)
        g = rp.gate({"channel": "ramtech", "title": "Cafe",
                     "screen_record": mp4})
        assert g["ok"], g
        os.unlink(mp4)
    finally:
        os.unlink(png3)

    print("test_ramtech_p0 PASS")

if __name__ == "__main__":
    main()
