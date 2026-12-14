"""Nightly pack — GitHub Actions cron ka output, app Settings se import.

Key sirf GitHub Secrets mein (GROQ_API_KEY/GEMINI_API_KEY aadi); browser
mein key kabhi nahi. Pack mein trend + teenon channel ke dynamic prompt
+ analytics haalat + asal API ginati. App ise import karke pipeline
idea banati hai. Render bhaari kaam yahan nahi (2,000 minute/mahina limit).

Dedupe + hook rotation (14 Dec fix): pehle topic bhi pakka tha, seed bhi
topic+channel se pakka, hook history kabhi pass hi nahi hoti thi aur
prompt_history.json CI runner par persist nahi hoti (repo mein commit
wapas nahi jata) — matlab har raat wahi prompt, wahi hook. Ab:
- history/hook_history bahar se aati hai (nightly_run Supabase state se
  deta hai; wahi asal jagah hai jo raat-dar-raat bachi rehti hai),
- har channel ka hook hook_rotation se history ke saath chuna jata hai
  aur prompt ke andar jata hai (hash bhi badalta hai),
- seed mein tareekh hai, aur repeat hash par engine seed badal kar
  naya combo dhoondhta hai (dynamic_prompt_engine.generate),
- pack apni updated promptHistory/hookHistory saath le jata hai taaki
  merge use state mein likh sake. Bina Supabase ke ye history sirf
  pack artifact mein rahegi — agle CI run ko woh nahi milegi, ye
  seema pack ke historyNote mein saaf likhti hai.
"""
import datetime, json
import os
from analytics_api import pull_all, winner_flop
from comment_dm_engine import nightly_reply_drafts
from dynamic_prompt_engine import generate
from hook_rotation import next_hook
from official_trends import collect
from checklist_ops import ops_report

USAGE_NAMES = {"groq": "Groq", "gemini": "Gemini", "nvidia-nemotron": "NVIDIA"}
HISTORY_CAP = 500          # ~90 din x 3 channel se zyada
HOOK_HISTORY_CAP = 60      # 5 poore 12-hook cycle


def _history_hashes():
    """90-din anti-repeat: prompt_history.json (repo mein, sirf hash).
    Ye sirf local fallback hai — CI mein file wapas commit nahi hoti,
    isliye asal history Supabase state se aani chahiye (nightly_run)."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompt_history.json")
    try:
        return json.load(open(path)).get("hashes", [])
    except Exception:
        return []


def _save_history(hashes):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompt_history.json")
    try:
        json.dump({"hashes": list(dict.fromkeys(hashes))[-HISTORY_CAP:]},
                  open(path, "w"))
    except Exception:
        pass


def _hook_scores(rows):
    """Analytics rows mein hook_id ho tabhi winner-hook wazan milega.
    YouTube API rows mein abhi hook_id aata hi nahi — bina data ke
    nakli score nahi banega, rotation sirf history se chalegi."""
    scores = {}
    for r in rows or []:
        hid = r.get("hook_id") if isinstance(r, dict) else None
        if hid:
            scores[hid] = scores.get(hid, 0) + (
                r.get("views", 0) + 20 * r.get("shares", 0)
                + 20 * r.get("saves", 0))
    return scores or None


TOPICS = {"snap": "shayari intezaar", "ramtech": "cafe QR ordering demo",
          "editing": "wedding before after"}


def build_pack(history=None, hook_history=None, topics=None, today=None,
               analytics=None, use_llm=True, history_source=None, posts=None):
    """history: pichhle prompt hash (purana->naya). hook_history:
    {channel: [hook_id...]}. Dono nightly_run state se deta hai;
    na milein toh repo-file fallback (local) / khaali hook history."""
    topics = topics or TOPICS
    today = today or datetime.date.today().isoformat()
    if analytics is None:
        analytics = pull_all(days=14, posts=posts)
    rows = analytics.get("rows") or (analytics.get("youtube_videos") or {}).get("rows") or []
    from_state = history is not None or hook_history is not None
    history = list(dict.fromkeys(
        history if history is not None else _history_hashes()))
    hook_history = {ch: list((hook_history or {}).get(ch) or [])
                    for ch in topics}
    scores = _hook_scores(rows)
    prompts, usage, hooks = [], {}, {}
    for channel, topic in topics.items():
        hook = next_hook(channel, topic, history=hook_history[channel],
                         analytics=scores, seed=f"{today}:{channel}")
        hooks[channel] = hook
        r = generate(channel, topic, analytics=rows, history=history,
                     seed=f"{today}:{channel}:{topic}", hook=hook,
                     use_llm=use_llm)
        r["hook"] = hook
        prompts.append(r)
        if r.get("hash") and not r.get("repeat_90d"):
            history.append(r["hash"])
            hook_history[channel].append(hook["hook_id"])
        if r.get("source") in USAGE_NAMES:
            name = USAGE_NAMES[r["source"]]
            usage[name] = {"calls": usage.get(name, {}).get("calls", 0) + 1,
                           "last": datetime.datetime.now().isoformat()}
    history = list(dict.fromkeys(history))[-HISTORY_CAP:]
    hook_history = {ch: h[-HOOK_HISTORY_CAP:]
                    for ch, h in hook_history.items()}
    if not from_state:
        _save_history(history)
    reply_drafts, reply_status = nightly_reply_drafts()
    # Auto-post wiring haalat pack mein — taale band hon toh dry-run hi,
    # network nahi (posting.py ka niyam). Secret naam haan/naa, value nahi.
    try:
        from posting import wiring_status
        posting_status = wiring_status()
    except Exception as e:
        posting_status = {"error": f"posting wiring jaanch fail: {e}"}
    return {"built": datetime.datetime.now().isoformat(),
            "trends": collect(), "prompts": prompts,
            "replyDrafts": reply_drafts, "replyStatus": reply_status,
            "analytics": analytics, "winnerFlop": winner_flop(rows),
            "usage": usage,
            "checklistOps": ops_report(topics, analytics_rows=rows,
                                       hooks=hooks),
            "posting": posting_status,
            "promptHistory": history, "hookHistory": hook_history,
            "historySource": history_source or (
                "supabase-state" if from_state else "repo-file-local"),
            "historyNote": (
                "history Supabase state se aayi aur wahi wapas likhi "
                "jayegi — dedupe/hook rotation raat-dar-raat chalega"
                if from_state else
                "Supabase state nahi mila — history sirf is pack/"
                "repo-file mein hai, agla CI run use nahi dekhega; "
                "dedupe tabhi pakka hoga jab SUPABASE secrets lagein"),
            "note": "key GitHub Secrets mein hai; ye pack bina key ke hai"}


if __name__ == "__main__":
    print(json.dumps(build_pack(), ensure_ascii=False, indent=2))
