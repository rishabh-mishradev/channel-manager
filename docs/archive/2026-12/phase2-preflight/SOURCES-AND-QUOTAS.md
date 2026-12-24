# Phase 2 Preflight — Sources & Quotas (14 Dec 2026)
Sab free, card kahin nahi. Over-limit = rukna/wait, charge kabhi nahi.

| Source | Kaam | Free quota / seema | Note |
|---|---|---|---|
| Google Trends RSS (IN) | trend topic | bina key, halka use | official feed, scrape nahi |
| YouTube Data API v3 search.list | trend video jaanch | 10,000 units/din project; search = 100 units | din mein ≤20 search rakho, baaki bacha kar |
| YouTube Analytics API v2 | apne channel ke number | OAuth owner token (YT_REFRESH_<CH>), data 48-72h peeche | 24h snapshot aksar khaali — null, gadha nahi |
| Instagram Graph insights | apne media ke number | IG_TOKEN_<CH>, Professional account | demographics 100+ follower par; reach ≠ views |
| IG content_publishing_limit | post limit | endpoint se asal | andaza kabhi nahi |
| Rishabh saved links | manual trend evidence | — | uske save kiye link hi, bot scroll BAN |
| CSV import (Studio/IG export) | backup raasta | manual | API band ho toh yahi, number wahi sach |

## Quota niyam
- Har pull se pehle quota router jaanch (Phase 1 wala); unknown quota =
  wait, available maan kar aage nahi.
- Ek nightly mein: trend collect ≤1 baar, snapshot sirf due band wale
  post, per-channel loop — teeno channel alag hisaab.
- 429/quota error = WAITING_FOR_FREE_QUOTA, retry loop nahi.
- Koi paid tier, koi card, koi teesri-party scraper — kabhi nahi.
