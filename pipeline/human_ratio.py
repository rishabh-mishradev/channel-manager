"""#24 Human ratio tracker — channel poora AI/faceless na lage.

Har post par nishan: face (Rishabh camera par), own_voice (uski
awaaz), own_work (uska asal kaam/demo/edit), ai_only.
Target brand_bible se (default 30% human chhua hua post, rolling
14 din). Kam ho toh agla slot human wala pakka — hisaab code kare,
yaad par na chhode.
"""
import datetime, json, os
from brand_bible import channel_brand

HUMAN_KINDS = ("face", "own_voice", "own_work")

def _day(d):
    return d if isinstance(d, datetime.date) else datetime.date.fromisoformat(str(d)[:10])

def ratio(entries, channel, days=14, today=None):
    """entries: [{channel,date,kinds:[...]}] -> rolling ratio report."""
    today = _day(today) if today else datetime.date.today()
    start = today - datetime.timedelta(days=days - 1)
    mine = [e for e in entries if e.get("channel") == channel
            and start <= _day(e["date"]) <= today]
    human = [e for e in mine if set(e.get("kinds", [])) & set(HUMAN_KINDS)]
    target = channel_brand(channel).get("human_target_ratio", 0.3)
    r = len(human) / len(mine) if mine else 0.0
    # Agle kitne human post chahiye ratio target tak (agar baaki sab human hon)
    need = 0
    while mine and (len(human) + need) / (len(mine) + need) < target:
        need += 1
        if need > 50:
            break
    return {"channel": channel, "days": days, "posts": len(mine),
            "human_posts": len(human), "ratio": round(r, 3), "target": target,
            "ok": bool(mine) and r >= target,
            "next_slot_must_be_human": (not mine) or r < target,
            "human_posts_needed": need,
            "note": ("data nahi — pehla post human wala rakho" if not mine else
                     "theek hai" if r >= target else
                     f"ratio kam hai — agle {max(need,1)} post face/own-voice/own-work wale rakho")}

class HumanLog:
    def __init__(self, path):
        self.path = path
        self.entries = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                self.entries = json.load(f)
    def add(self, channel, kinds, date=None, title=""):
        bad = set(kinds) - set(HUMAN_KINDS) - {"ai_only"}
        if bad:
            raise ValueError(f"kind galat: {bad}")
        e = {"channel": channel, "kinds": list(kinds), "title": title,
             "date": str(_day(date) if date else datetime.date.today())}
        self.entries.append(e)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.entries, f, ensure_ascii=False, indent=2)
        return e
    def report(self, channel, days=14, today=None):
        return ratio(self.entries, channel, days, today)
