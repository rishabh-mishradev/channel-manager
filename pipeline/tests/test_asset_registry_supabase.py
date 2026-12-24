import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import asset_registry as reg

ENV = {"SUPABASE_URL": "https://x.supabase.co",
       "SUPABASE_SERVICE_ROLE_KEY": "test-key"}
SHA = "sha256-" + "a" * 64

def _entry(job="j1", channel="snap"):
    st = {"assetRegistry": []}
    r = reg.register(st, SHA, channel, job, content_type="reel",
                     source="channel-manager-generated",
                     rights="own-generated")
    assert r["ok"], r
    return r["entry"]

def test_insert_remote_asal_post():
    calls = []
    entry = _entry()
    def opener(method, url, headers, body):
        calls.append((method, url, headers, json.loads(body)))
        # Asal PostgREST return=representation poori row deta hai;
        # insert_remote ab wahi row verify karta hai (sakhti).
        return 201, json.dumps([reg.db_row(entry)])
    r = reg.insert_remote(entry, env=ENV, opener=opener)
    assert r["ok"] and r["status"] == "inserted", r
    m, url, h, row = calls[0]
    assert m == "POST" and url.endswith("/rest/v1/asset_registry")
    assert "ignore-duplicates" in h["Prefer"]
    assert row["sha256"] == SHA and row["rights"] == "own-generated"
    assert row["source"] == "channel-manager-generated"

def test_duplicate_wahi_job_existing_dusra_blocked():
    def opener_same(method, url, headers, body):
        if method == "POST": return 201, "[]"
        return 200, json.dumps([{"asset_id": "asset-x", "job_id": "j1",
                                 "channel": "snap"}])
    r = reg.insert_remote(_entry(), env=ENV, opener=opener_same)
    assert r["ok"] and r["status"] == "existing", r
    def opener_diff(method, url, headers, body):
        if method == "POST": return 201, "[]"
        return 200, json.dumps([{"asset_id": "asset-x", "job_id": "j9",
                                 "channel": "ramtech"}])
    r = reg.insert_remote(_entry(), env=ENV, opener=opener_diff)
    assert not r["ok"] and r["status"] == "blocked", r

def test_table_na_ho_saaf_error_jhootha_ok_nahi():
    def opener(method, url, headers, body):
        return 404, '{"code":"PGRST205"}'
    r = reg.insert_remote(_entry(), env=ENV, opener=opener)
    assert not r["ok"] and "schema.sql" in r["error"], r
    r = reg.insert_remote(_entry(), env={}, opener=opener)
    assert not r["ok"] and r["status"] == "skipped", r

def test_sync_state_remote_hisaab():
    entry = _entry()
    st = {"assetRegistry": [entry]}
    def opener(method, url, headers, body):
        return 201, json.dumps([reg.db_row(entry)])
    out = reg.sync_state_remote(st, env=ENV, opener=opener)
    assert out == {"ok": 1, "existing": 0, "errors": []}, out
    assert reg.sync_state_remote({}, env=ENV, opener=opener)["ok"] == 0

def test_phase2_preflight_docs():
    base = os.path.join(os.path.dirname(__file__), "..", "..",
                        "docs", "archive", "2026-12", "phase2-preflight")
    for name in ("EXISTING-CODE-AUDIT.md", "CONTRACTS-AND-ARCHITECTURE.md",
                 "SOURCES-AND-QUOTAS.md", "ACCEPTANCE-PLAN.md"):
        text = open(os.path.join(base, name), encoding="utf-8").read()
        assert len(text) > 500, name
    audit = open(os.path.join(base, "EXISTING-CODE-AUDIT.md"),
                 encoding="utf-8").read()
    assert "Reach = views" in audit and "Missing metric = 0" in audit

if __name__ == "__main__":
    for n, f in sorted(globals().items()):
        if n.startswith("test_"): f(); print("PASS", n)
