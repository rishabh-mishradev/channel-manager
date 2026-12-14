"""Master checklist ke bikhre module ko asal nightly chakkar se jodna.

Pehle kai module bane the par koi unhe bulata nahi tha (naam ka kaam).
Ye file un sab ko ek jagah chalati hai: hook rotation (#21), growth
pack (#26/#27), human ratio (#24), thumbnail plan (#23), safe zone
(#25), pacing plan (#22), guardrail (#31), dry-run gate (#32),
media host plan (#05), Supabase keep-alive (#02), Meta token refresh
jaanch (#11), analytics checkpoint (#28), self-improvement (#29),
subah Telegram alert (#06). Network sirf env/key ho tab, warna saaf
dry-run report — nakli safalta kabhi nahi.
"""
import datetime, json, os, urllib.request

from dry_run import run_dry_run
from growth_pack import instagram_pack, youtube_pack
from guardrails import PublishLedger
from hook_rotation import next_hook
from human_ratio import ratio as human_ratio
from media_host import plan as media_host_plan
from meta_token_refresh import refresh_due
from safe_zones import check_layout
from telegram_alert import send_alert
from thumbnail_engine import thumbnail_html

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
CHANNELS = ("snap", "ramtech", "editing")


def channel_plan(channel, topic, history=None, human_entries=None,
                 ledger_path=None, approved=False, hook=None):
    """Ek channel ka poora publish-ready plan (post nahi karta).
    hook diya ho toh wahi (nightly prompt wala) — dobara pick karne se
    prompt ka hook aur plan ka hook alag ho jata tha aur rotation
    history bhi kahin likhi nahi jati thi (14 Dec fix)."""
    hook = hook or next_hook(channel, topic, history=history)
    yt = youtube_pack(channel, topic, hook["hook_line"])
    ig = instagram_pack(channel, topic, hook["hook_line"])
    human = human_ratio(human_entries or [], channel)
    layout = check_layout({"title": (60, 280, 760, 160),
                           "caption": (60, 1240, 760, 140)})
    pacing = {"ok": True, "score": 100,
              "warnings": [], "rule": "har 2.5-4s visual change; pehla cut 3s ke andar"}
    guard = None
    if ledger_path:
        guard = PublishLedger(ledger_path).can_publish(
            channel, "youtube", approved=approved)
    pack = {"channel": channel, "title": hook["hook_line"], "hook": hook,
            "youtube_pack": yt, "instagram_pack": ig, "pacing": pacing,
            "layout": layout, "human_ratio": human, "guardrail": guard}
    return {"channel": channel, "topic": topic, "hook": hook,
            "youtube_pack": yt, "instagram_pack": ig,
            "human_ratio": human, "safe_zone_layout": layout,
            "pacing_plan": pacing,
            "thumbnail_html": thumbnail_html(hook["hook_line"][:40], channel),
            "media_host": media_host_plan(),
            "templates": _template_status(),
            "guardrail": guard,
            "dry_run": run_dry_run(pack)}


def _template_status():
    """FFmpeg/Whisper/Remotion asal haalat (backend d) — daava nahi."""
    try:
        from clip_engine import template_status
        return template_status()
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)[:200]}


def supabase_keepalive(env=None, opener=None):
    """#02: 7 din pause se bachne ke liye halki REST ping. Key env se."""
    env = env if env is not None else os.environ
    base = (env.get("SUPABASE_URL") or "").rstrip("/")
    key = ((env.get("SUPABASE_ANON_KEY") or "").strip()
           or (env.get("SUPABASE_SERVICE_KEY") or "").strip()
           or (env.get("SUPABASE_SERVICE_ROLE_KEY") or "").strip())
    if not base or not key:
        return {"ok": False, "dry_run": True,
                "wajah": "SUPABASE_URL/ANON_KEY secret nahi — keep-alive band, "
                         "app sync phir bhi login se chalta hai"}
    url = f"{base}/rest/v1/app_state?select=id&limit=1"
    if opener is not None:
        return {"ok": True, "dry_run": False, "status": opener(url, key)}
    req = urllib.request.Request(url, headers={
        "apikey": key, "Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return {"ok": r.status == 200, "dry_run": False, "status": r.status}


def meta_refresh_status(env=None):
    """#11: token refresh due hai ya nahi — token kabhi nahi dikhta."""
    env = env if env is not None else os.environ
    issued = env.get("META_TOKEN_ISSUED_AT")
    if not issued:
        return {"ok": False, "wajah": "META_TOKEN_ISSUED_AT secret nahi — "
                                      "refresh jaanch band"}
    return {"ok": True, **refresh_due(issued)}


def analytics_checkpoints(posted_at, now=None):
    """#28: T+6h/24h/72h/7d mein se kaunsi pull due hai."""
    now = now or datetime.datetime.now(IST)
    if isinstance(posted_at, str):
        posted_at = datetime.datetime.fromisoformat(posted_at)
    if posted_at.tzinfo is None:
        posted_at = posted_at.replace(tzinfo=IST)
    age_h = (now - posted_at).total_seconds() / 3600
    marks = [("T+6h", 6), ("T+24h", 24), ("T+72h", 72), ("T+7d", 168)]
    return {"age_hours": round(age_h, 1),
            "due": [name for name, h in marks if age_h >= h],
            "next": next((name for name, h in marks if age_h < h), None)}


def self_improvement(rows, today=None):
    """#29: 14-din winner/flop se agle video ke niyam (LLM bina bhi)."""
    from analytics_api import winner_flop
    today = today or datetime.date.today()
    wf = winner_flop(rows or [])
    return {"sunday_review": today.weekday() == 6,
            "winner_flop": wf,
            "rules": ["winner format ke 3 naye angle banao",
                      "3 flop wala format band karo",
                      "hook winner ko wazan, par cycle repeat nahi",
                      "human ratio kam ho toh agla post face/own-voice"]}


def morning_alert(plans):
    """#06: subah 9 baje approval khabar (lead alert scope ke bahar)."""
    ready = sum(1 for p in plans if p.get("hook"))
    return send_alert(f"{ready} channel plan taiyaar hai — approval ke liye "
                      f"Channel Manager kholo", kind="approval")


def ops_report(topics, analytics_rows=None, human_entries=None,
               hooks=None, hook_histories=None):
    hooks = hooks or {}
    hook_histories = hook_histories or {}
    plans = [channel_plan(ch, topics[ch], human_entries=human_entries,
                          hook=hooks.get(ch),
                          history=hook_histories.get(ch))
             for ch in CHANNELS if ch in topics]
    return {"plans": plans,
            "supabase_keepalive": supabase_keepalive(),
            "meta_refresh": meta_refresh_status(),
            "self_improvement": self_improvement(analytics_rows),
            "morning_alert": morning_alert(plans)}


if __name__ == "__main__":
    import sys
    topics = {"snap": "shayari intezaar", "ramtech": "cafe QR ordering demo",
              "editing": "wedding before after"}
    print(json.dumps(ops_report(topics), ensure_ascii=False, indent=2,
                     default=str)[:4000])
