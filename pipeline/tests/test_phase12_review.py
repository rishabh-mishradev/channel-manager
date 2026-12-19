import datetime, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import channel_manifest as cm

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")

def test_ist_date_taala():
    # UTC 16 Dec 20:00 = IST 17 Dec 01:30 — taala IST se khulega
    now = datetime.datetime(2026, 12, 16, 20, 0,
                            tzinfo=datetime.timezone.utc)
    assert cm.ist_today(now) == datetime.date(2026, 12, 17)
    # UTC 16 Dec 10:00 = IST 16 Dec 15:30 — band
    now2 = datetime.datetime(2026, 12, 16, 10, 0,
                             tzinfo=datetime.timezone.utc)
    assert cm.ist_today(now2) == datetime.date(2026, 12, 16)
    env = {"POSTING_ENABLED": "true"}
    assert not cm.posting_allowed(cm.ist_today(now2), env)[0]
    assert cm.posting_allowed(cm.ist_today(now), env, state={'postingFinalOk': True})[0]

def test_faisla_15dec_per_platform_separate():
    # Faisla 15 Dec 2026: FrameWala final, 6/week har platform alag,
    # quota block hata. Explicit destination phir bhi lazmi hai.
    for ch in ("editing", "ramtech"):
        assert cm.MANIFEST["channels"][ch]["distribution"] == \
            "per_platform_separate"
        assert cm.MANIFEST["channels"][ch]["weekly"]["reels_per_platform"] == 6
        assert cm.destinations({"channel": ch,
                                "destinations": ["youtube"]})["ok"]
        assert cm.destinations({"channel": ch,
                                "platform": "instagram"})["ok"]
        assert not cm.destinations({"channel": ch, "platform": "both"})["ok"]
        assert not cm.destinations({"channel": ch})["ok"]
    assert cm.MANIFEST["channels"]["editing"]["name"] == "FrameWala"
    assert cm.destinations({"channel": "snap", "destinations":
        ["youtube", "instagram"]})["destinations"] == \
        ["youtube", "instagram"]
    import ramtech_p0
    st = {"posts": []}
    ramtech_p0.weekly_seed(st, datetime.date(2026, 12, 14))
    assert len(st["posts"]) == 2  # din-wise: 1 master x 2 platform
    assert {p["platform"] for p in st["posts"]} == {"youtube", "instagram"}
    assert all(p["destinations"] == [p["platform"]] for p in st["posts"])

def test_novelty_unknown_missing_ledger_block():
    assert not cm.novelty_gate({}, "snap", script="x")["ok"]
    assert not cm.novelty_gate({"noveltyLedger": "kharab"},
                               "snap", script="x")["ok"]
    assert not cm.novelty_gate({"noveltyLedger": [42]},
                               "snap", script="x")["ok"]
    assert not cm.novelty_gate({"noveltyLedger": []},
                               "galat", script="x")["ok"]
    st = {"noveltyLedger": []}
    assert cm.novelty_gate(st, "snap", script="naya")["ok"]
    cm.novelty_record(st, "snap", job_id="1", script="naya")
    assert not cm.novelty_gate(st, "snap", script="naya")["ok"]
    assert cm.novelty_gate(st, "ramtech", script="naya")["ok"]
    import effect_recipe
    assert effect_recipe.COOLDOWN == 60

def test_sha_approval_fnv_band():
    p = {"title": "t", "channel": "snap", "platform": "instagram",
         "media_url": "https://x/v.mp4"}
    p["approval_fingerprint"] = cm.approval_sha(p, b"video-bytes")
    assert p["approval_fingerprint"].startswith("sha256-")
    assert cm.approval_valid(p, b"video-bytes")["ok"]
    assert not cm.approval_valid(p, b"badla")["ok"]
    assert not cm.approval_valid(dict(p, caption="badla"),
                                 b"video-bytes")["ok"]
    # FNV / missing / bina media = band
    assert not cm.approval_valid(
        dict(p, approval_fingerprint="fnv-abc"), b"video-bytes")["ok"]
    assert not cm.approval_valid(dict(p, approval_fingerprint=""),
                                 b"video-bytes")["ok"]
    assert not cm.approval_valid(p)["ok"]  # media SHA nahi
    # registry SHA se bhi wahi fingerprint
    p2 = dict(p, asset_sha256=cm.asset_sha(b"video-bytes"))
    assert cm.approval_sha(p2) == p["approval_fingerprint"]
    assert cm.approval_valid(p2)["ok"]
    for fn in ("app.js", os.path.join("deploy", "app.js")):
        src = open(os.path.join(ROOT, fn), encoding="utf-8").read()
        assert "fnv-" not in src and "sha256Hex" in src
        assert "bina dekhe approve karein" not in src

def test_asset_registry_schema():
    schema = open(os.path.join(ROOT, "schema.sql"), encoding="utf-8").read()
    assert "create table if not exists public.asset_registry" in schema
    assert "sha256 text not null unique" in schema
    assert "revoke update, delete on public.asset_registry" in schema
    st = {}
    sha = cm.asset_sha(b"file")
    assert cm.asset_register(st, sha, "snap", "j1",
                             content_type="reel")["ok"]
    assert st["assetRegistry"][0]["content_type"] == "reel"
    assert not cm.asset_register(st, "sha256-junk", "snap", "j2")["ok"]
    assert not cm.asset_register(st, cm.asset_sha(b"x"),
                                 "galat", "j2")["ok"]

def test_quota_unknown_wait():
    # haal pata nahi = wait, ready kabhi nahi
    assert cm.quota_route("song", {})["status"] == "WAITING_FOR_FREE_GPU"
    assert cm.quota_route("song", {"kaggle": False})["status"] == \
        "WAITING_FOR_FREE_GPU"
    assert cm.quota_route("image", {"cloudflare_flux": True})["route"] \
        == "cloudflare_flux"
    assert cm.quota_route("ajnabee", {})["route"] is None
    assert cm.quota_route("song", {"kaggle": True})["route"] == "kaggle"

def test_tests_workflow():
    yml = open(os.path.join(ROOT, ".github", "workflows",
                            "tests.yml"), encoding="utf-8").read()
    assert "pipeline/tests/test_" in yml and "tests/*.test.js" in yml
    assert "secrets." not in yml
    # lane D path filter "deploy/**" hai, deploy action nahi —
    # path lines chhod kar deploy shabd kahin na ho
    assert all("deploy" not in l.lower() or "deploy/**" in l
               for l in yml.splitlines())

if __name__ == "__main__":
    for n, f in sorted(globals().items()):
        if n.startswith("test_"):
            f(); print("PASS", n)
