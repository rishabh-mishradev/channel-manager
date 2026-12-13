"""#31 Daily cap + kill switch + approval lock — publish ka darwaza.

Teen taale, teeno pass tabhi publish:
1. Kill switch: env PUBLISH_KILL_SWITCH=1 ya kill file maujood ->
   sab band, koi bahana nahi. Rishabh kabhi bhi rok sake.
2. Daily cap: channel+platform par brand_bible wala cap (IST din).
   IG ka asal cap content_publishing_limit endpoint se bhi jaancho
   (analytics_api) — ye local cap usse pehle ki rok hai.
3. Approval lock: Rishabh ki haan (approved=True) bina publish nahi,
   jab tak woh khud auto-posting ki haan na de de.
Ledger JSON mein ginati; din badalte hi nayi ginati (IST).
"""
import datetime, json, os
from brand_bible import channel_brand

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

def _today_ist(now=None):
    now = now or datetime.datetime.now(IST)
    if now.tzinfo is None:
        now = now.replace(tzinfo=IST)
    return now.astimezone(IST).date().isoformat()

def kill_switch_on(kill_file=None, env=None):
    env = env if env is not None else os.environ
    if str(env.get("PUBLISH_KILL_SWITCH", "")).strip() in ("1", "true", "yes"):
        return True, "env PUBLISH_KILL_SWITCH on hai"
    kf = kill_file or env.get("PUBLISH_KILL_FILE")
    if kf and os.path.exists(kf):
        return True, f"kill file maujood hai: {kf}"
    return False, ""

class PublishLedger:
    def __init__(self, path):
        self.path = path
        self.data = {"counts": {}, "log": []}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                self.data = json.load(f)
    def _save(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
    def count_today(self, channel, platform, now=None):
        return self.data["counts"].get(f"{_today_ist(now)}:{channel}:{platform}", 0)
    def can_publish(self, channel, platform, approved=False, kill_file=None,
                    env=None, now=None):
        reasons = []
        killed, why = kill_switch_on(kill_file, env)
        if killed:
            reasons.append(f"KILL SWITCH: {why}")
        cap = channel_brand(channel).get("daily_cap", {}).get(platform)
        used = self.count_today(channel, platform, now)
        if cap is not None and used >= cap:
            reasons.append(f"daily cap poora: {channel}/{platform} {used}/{cap} (IST)")
        if not approved:
            reasons.append("Rishabh ki haan (approval) nahi mili — publish band")
        return {"ok": not reasons, "reasons": reasons,
                "used_today": used, "cap": cap, "date_ist": _today_ist(now)}
    def record_publish(self, channel, platform, title="", now=None):
        key = f"{_today_ist(now)}:{channel}:{platform}"
        self.data["counts"][key] = self.data["counts"].get(key, 0) + 1
        self.data["log"].append({"date_ist": _today_ist(now), "channel": channel,
                                  "platform": platform, "title": title})
        self._save()
        return self.data["counts"][key]
