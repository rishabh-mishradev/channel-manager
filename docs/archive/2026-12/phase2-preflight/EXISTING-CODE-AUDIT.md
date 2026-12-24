# Phase 2 Preflight — Existing Code Audit (14 Dec 2026)
Documentation only. Phase 2 implementation Phase 1.3R acceptance ke baad hi.
Posting taala: 16 Dec 2026 ke baad + Rishabh final OK — is doc se kuch nahi khulta.

## Jo pehle se hai
- `pipeline/analytics_api.py`: YouTube Analytics v2 per-channel
  (`youtube_channel_analytics`, YT_REFRESH_<CH> exchange), Instagram Graph
  per-channel (`instagram_channel_analytics`, IG_TOKEN_<CH> + verified uid),
  `pull_all_channels`, `map_metrics_to_posts` (external-id pehle, ek-matra
  title fallback), `apply_metrics_to_posts`, CSV import (`parse_csv_metrics`),
  `instagram_publishing_limit` endpoint.
- `pipeline/official_trends.py`: Google Trends RSS (IN, bina key), YouTube
  Data API search (key ho toh), Rishabh ke saved links. Scrape/bot BAN —
  ye niyam Phase 2 mein bhi pakka.
- App state: `db.trends`, post par views/likes/comments/shares/saves/
  retention/avg_percentage_viewed/watch_time_hours/subscribers fields.
- `winner_flop()` + score = views + 20*shares + 20*saves + 5*comments.

## Pakdi gayi kamiyaan (Phase 2 mein fix, abhi nahi)
1. **Reach = views galti:** `normalize_rows` mein `views = n("views","reach")`
   — Instagram reach views nahi hai. Phase 2: alag `reach` field, views
   na mile toh `null`, reach se bharna band.
2. **Missing metric = 0:** `n()` na mile toh 0.0 — "data nahi aaya" aur
   "asal 0" ek ho jata hai, winner/flop galat. Phase 2: missing = `null`,
   score sirf maujood metric par, `metrics_complete` flag.
3. **Unmatched winner/flop:** `winner_flop` saare platform/channel/format
   ek saath rank karta hai — 60s song vs 15s reel ki tulna bekaar.
   Phase 2: matched cohort (channel+platform+format+age-band) ke andar hi
   rank, cohort < 6 toh daava nahi.
4. **Snapshot nahi:** metrics post par overwrite hote hain, 24h/72h/7d
   history nahi — growth curve aur sahi-age tulna mumkin nahi.
5. **Trend observation shape nahi:** trends sirf topic+source; channel
   fit, expiry, evidence link, quota kharch — kuch record nahi.
6. **Quota hisaab nahi:** YT Data API units / Graph calls ka budget
   record nahi; Phase 2 quota router (Phase 1 wala) se judna hai.
7. YT Analytics data 48-72h peeche — 24h snapshot YT par aksar khaali
   milega; ye seema contract mein saaf likhi jayegi, number nahi gadha jayega.
