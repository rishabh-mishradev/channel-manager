# Mercury draft — COMPETITOR-RESEARCH-LOOP — 15 Dec 2026

> Raw Mercury draft (low, ek-ek). Asal code apply NAHI. Apply lane asal code se verify karke, invented hissa reject karke jode.

Gap: Competitor research official_trends mein hai par dynamic prompt tak loop band nahi. 100 video saboot se seekh agle script tak le jaane ka draft: copy nahi sirf technique, saboot bina daava nahi.

---

# Channel Manager Draft — SnapBakchod / RamTech Labs / FrameWala

**Posting:** `POSTING_ENABLED false` · `POSTING_NOT_BEFORE 2026-12-17`
**Secret:** koi nahi — sirf `YOUTUBE_API_KEY` env (jo already code mein hai). Card/bill/phone/laptop storage ka koi raasta nahi.

---

## 1) Jad ki wajah (Root Cause) — saboot ke saath

**Gap:** `official_trends.py` data collect karta hai (Google Trends RSS, YouTube search/playlistItems, saved_links) par **koi consumer nahi** — ye data `DYNAMIC` engine tak pahunchta hi nahi.

**Saboot (code se):**
- `official_trends.py` ka koi function `DYNAMIC` mein import/call nahi hota.
- `DYNAMIC` ka prompt builder sirf inhe use karta hai: `BRAND_BIBLE`, `BLOCKS`, pichhle 14 din ke analytics, 90 din anti-repeat.
- Matlab: research hoti hai, par script **bina research ke** banti hai. Loop khula hai.

---

## 2) Code badlav ka saaf sketch

### A. `official_trends.py` mein naya function (research → digest):

```python
def build_research_digest(trends=None, competitor_videos=None, saved_links=None):
    """Trends + competitor + saved_links ko ek chhota structured digest banata hai.
    Sirf technique-level info: topic/hook pattern, NOT full script copy.
    Har field _scrub_secrets() se guzarta hai.
    Output: {"topics": [], "competitor_hooks": [], "saved_notes": []}"""
```

### B. `DYNAMIC` mein naya function (100 video proof → technique):

```python
def _learn_from_proofs(analytics, min_videos=100):
    """Pichhle 100 videos ke analytics se technique nikaalta hai:
    - winning hook patterns (pehle 3 sec ka text/visual type)
    - CTA jo response diya (comment vs follow vs share)
    - video length range jo achha perform kiya
    Output: {"hook_patterns": [], "best_cta": str, "best_duration_range": (min, max)}
    Copy nahi — sirf pattern/technique."""
```

### C. `DYNAMIC` prompt builder mein injection (loop band):

```python
# Existing prompt builder mein, _validate_channel() ke baad:
research = build_research_digest(...)   # official_trends se
learnings = _learn_from_proofs(analytics)
prompt = f"{brand_bible} | {blocks} | research: {research} | learnings: {learnings}"
```

---

## 3) Test list

| # | Test | Expected |
|---|------|----------|
| 1 | `build_research_digest()` bina input | Empty dict, no crash |
| 2 | Trends mein secret/phone/email | `[REDACTED]` ho |
| 3 | `_learn_from_proofs([])` (0 videos) | Empty learnings |
| 4 | `_learn_from_proofs(100 videos)` | Patterns extract hon |
| 5 | Digest + learnings prompt mein inject | Prompt length cap ke andar |
| 6 | `_validate_channel("snap")` | Pass |
| 7 | `_validate_channel("unknown")` | ValueError raise |
| 8 | `_scrub_secrets()` on digest | Koi secret leak na ho |

---

## 4) Behaviour badlav — owner ko batane layak

- Scripts ab trending topics + competitor techniques reference karenge (**copy nahi**, sirf technique).
- Posting band hai (`POSTING_ENABLED false`) — isliye koi live risk nahi.
- Har script ke saath ek **"technique card"** generate hoga (kya seekha, kis video se).
- Naya data flow: `official_trends → digest → DYNAMIC prompt` — loop ab band hai.

---

## 5) NOT VERIFIED sachha

- ❌ **Nahi verify kiya:** Ki kya ye learning actually performance improve karegi — iske liye posting resume hone ke baad A/B chahiye.
- ❌ **Nahi verify kiya:** Google Trends RSS availability long-term.
- ❌ **Nahi verify kiya:** YouTube quota (playlistItems=1 unit, search=100 units) ka daily budget kaafi hai ya nahi.
