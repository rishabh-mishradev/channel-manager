"""Nightly pack — GitHub Actions cron ka output, app Settings se import.

Key sirf GitHub Secrets mein (GROQ_API_KEY/GEMINI_API_KEY aadi); browser
mein key kabhi nahi. Pack mein trend + teenon channel ke dynamic prompt
+ analytics haalat + asal API ginati. App ise import karke pipeline
idea banati hai. Render bhaari kaam yahan nahi (2,000 minute/mahina limit).
"""
import datetime, json
from analytics_api import instagram_publishing_limit, youtube_analytics
from dynamic_prompt_engine import generate
from official_trends import collect

TOPICS = {"snap": "shayari intezaar", "ramtech": "cafe QR ordering demo",
          "editing": "wedding before after"}

def build_pack():
    end = datetime.date.today(); start = end - datetime.timedelta(days=14)
    prompts, usage = [], {}
    for channel, topic in TOPICS.items():
        r = generate(channel, topic)
        prompts.append(r)
        if r.get("source") in ("groq", "gemini"):
            name = r["source"].capitalize()
            usage[name] = {"calls": usage.get(name, {}).get("calls", 0) + 1,
                           "last": datetime.datetime.now().isoformat()}
    return {"built": datetime.datetime.now().isoformat(),
            "trends": collect(), "prompts": prompts, "replyDrafts": [],
            "analytics": {"youtube": youtube_analytics(str(start), str(end)),
                          "instagram_limit": instagram_publishing_limit()},
            "usage": usage,
            "note": "key GitHub Secrets mein hai; ye pack bina key ke hai"}

if __name__ == "__main__":
    print(json.dumps(build_pack(), ensure_ascii=False, indent=2))
