# Phase 2 Preflight — Contracts & Architecture (14 Dec 2026)
Documentation only; implementation Phase 1.3R acceptance ke baad.

## Chhe channel/platform contracts
Har observation/snapshot par `channel` ∈ {snap, ramtech, editing} aur
`platform` ∈ {youtube, instagram} lazmi — bina dono ke record band
(novelty registry wala fail-closed niyam yahan bhi).

### TrendObservation
{ id, channel, platform, topic, source, source_url, observed_at (IST),
  expires_at, evidence: {title|link|metric}, fit_reason, quota_cost,
  status: new|used|expired|rejected }
- Source sirf official: Google Trends RSS, YouTube Data API, apne
  account ke Graph insights, Rishabh ke saved links. Scrape kabhi nahi.
- Ek topic ek channel par ek baar; novelty last-60 se takraye toh rejected.

### AnalyticsSnapshot
{ post_id, channel, platform, external_id, captured_at (IST),
  age_band: 24h|72h|7d, views, reach, likes, comments, shares, saves,
  retention, avg_percentage_viewed, watch_time_hours, subscribers,
  metrics_complete: bool, source }
- Missing metric = null (0 kabhi nahi gadha jayega). Reach ≠ views.
- Snapshot append-only; post ke taaza number sabse naye snapshot se.
- 24h band: post ke 20-30h baad pehla capture; 72h: 66-84h; 7d: 6-8 din.
  Band miss ho toh agla capture usi band ka nahi kehlayega — age asal
  ghante mein bhi likha jayega (`age_hours`).

## Winner/flop methodology (matched cohort)
- Cohort = channel + platform + format (reel/song/shayari/comedy/demo/
  editing-style) + age_band. Cohort ke andar hi percentile rank.
- Cohort < 6 post: `enough_data: false`, koi daava nahi.
- Score sirf maujood metric par; shares/saves ka wazan barkarar par
  null metric score se bahar, post `metrics_complete:false` ke saath
  rank se bahar (list mein dikhega, winner nahi banega).
- Winner angle naye andaaz mein reuse (novelty gate ke andar), flop
  andaaz 14 din band — maujooda niyam, cohort ke saath pakka.

## Architecture
- Puller: maujooda `pull_all_channels` hi aadhar; snapshot writer naya
  hissa hoga, state mein `analyticsSnapshots[]` + trend ledger
  `trendObservations[]` (app_state canonical, DB table baad mein asset
  registry wale pattern par).
- Nightly mein ek kadam: due snapshots (age band) + trend collect,
  quota router se pehle jaanch; quota khatm = WAITING_FOR_FREE_QUOTA,
  nakli number kabhi nahi.
- Koi naya secret nahi: YT_REFRESH_*, IG_TOKEN_*, YOUTUBE_API_KEY
  maujooda GitHub Secrets hi chalenge.
