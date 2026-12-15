#!/usr/bin/env python3
"""Batch 4 data/nightly gates — offline, network/post bilkul nahi."""
import glob, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import analytics_api, asset_registry, dynamic_prompt_engine, guardrails
import hook_rotation, kaggle_api, nightly_pack, nightly_run
import storage_archive, supabase_sync

fails = []
def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

# analytics: basic date band, sahi date pass, CSV finite
chk("analytics basic date band",
    analytics_api._validate_date_range("20261201", "2026-12-02") is not None)
chk("analytics sahi date pass",
    analytics_api._validate_date_range("2026-12-01", "2026-12-02") is None)
rows = analytics_api.parse_csv_metrics("title,views\nx,10\ny,nan\n")
chk("analytics csv rows", len(rows) == 2 and rows[0]["views"] == 10.0)

# guardrails: approved truthy band, unknown channel band, corrupt quarantine
with tempfile.TemporaryDirectory() as d:
    p = os.path.join(d, "ledger.json")
    led = guardrails.PublishLedger(p)
    chk("guardrails approved=1 band",
        not led.can_publish("snap", "youtube", approved=1)["ok"])
    chk("guardrails approved True pass",
        led.can_publish("snap", "youtube", approved=True)["ok"])
    chk("guardrails unknown channel band",
        not led.can_publish("ajnabee", "youtube", approved=True)["ok"])
    with open(p, "w") as f:
        f.write("{toota")
    led = guardrails.PublishLedger(p)
    chk("guardrails corrupt fail-closed + quarantine",
        led.corrupt and led.broken
        and not led.can_publish("snap", "youtube", approved=True)["ok"]
        and glob.glob(p + ".corrupt.*.bak"))

# supabase: private IP band, asal host pass, object path slash pass
chk("supabase private host band",
    not supabase_sync._validate_url_host("https://127.0.0.1/x"))
chk("supabase asal host pass",
    supabase_sync._validate_url_host("https://x.supabase.co/x"))
chk("supabase object path slash pass",
    supabase_sync._safe_path_component("generation/p1/reel.mp4"))
chk("supabase traversal band",
    not supabase_sync._safe_path_component("../secret.mp4"))
chk("supabase CAS laga hai (Defect 6, test_supabase_cas_15dec)",
    hasattr(supabase_sync, "SupabaseConflictError"))

# storage: env khaali = disabled, route sahi
chk("storage disabled bina secret",
    storage_archive.archive_status(env={})["enabled"] is False)
chk("storage route video", storage_archive.route_for("x.mp4", 10)[0] == "video_final")
chk("storage env os.environ type pass",
    isinstance(storage_archive.archive_status(env=os.environ), dict))

# asset/kaggle: env Mapping, configured band bina secret
chk("asset remote cfg env dict",
    isinstance(asset_registry._remote_cfg({}), tuple))
chk("kaggle unconfigured", kaggle_api.configured({}) is False)
chk("kaggle env os.environ type pass",
    isinstance(kaggle_api.configured(os.environ), bool))

# nightly_run: thumbnail https hi, env os.environ par crash nahi, persist wiring
chk("nightly thumb https pass", nightly_run._valid_thumbnail_url("https://x/y.jpg"))
chk("nightly thumb http band", not nightly_run._valid_thumbnail_url("http://x/y.jpg"))
chk("nightly ensure os.environ crash nahi",
    nightly_run.ensure_reel_job({"posts": []}, os.environ) is None)
src = open(os.path.join(os.path.dirname(__file__), "..", "nightly_run.py"),
           encoding="utf-8").read()
chk("nightly persist wiring barkarar", "persist=client.upsert" in src)

# nightly_pack: malformed history saaf, pack banta hai (analytics diya, network nahi)
pack = nightly_pack.build_pack(
    history=["bad", "a" * 64], hook_history={"snap": ["h"]},
    topics={"snap": "mohabbat"}, today="2026-12-15",
    use_llm=False, analytics={})
chk("nightly_pack pack bana", bool(pack.get("prompts")))
try:
    nightly_pack.build_pack(topics=["galat"], analytics={})
    chk("nightly_pack galat topics band", False)
except ValueError:
    chk("nightly_pack galat topics band", True)

# dynamic/hook: local generate + hook, galat channel band
gen = dynamic_prompt_engine.local_generate("snap", "mohabbat", seed=1)
chk("dynamic local generate", gen.get("channel") == "snap" and gen.get("prompt"))
hook = hook_rotation.next_hook("snap", "mohabbat", seed=1)
chk("hook rotation", hook.get("hook_id") and hook.get("hook_line"))
try:
    hook_rotation.next_hook("ajnabee", "mohabbat", seed=1)
    chk("hook galat channel band", False)
except Exception:
    chk("hook galat channel band", True)

print(f"TOTAL {25 - len(fails)} pass {len(fails)} fail")
sys.exit(1 if fails else 0)
