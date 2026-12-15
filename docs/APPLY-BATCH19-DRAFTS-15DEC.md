# Apply Batch 19 — 10 Mercury draft + Claude output kamiyan (15 Dec 2026)

10 unapplied Mercury draft asal pipeline code mein jud gaye, Claude
audit ki output kamiyan bhi shamil hain. Laptop/push/post/deploy
kuch nahi hua. Posting taale band (`POSTING_ENABLED: "false"`
workflows mein, 17 Dec 2026 IST floor manifest mein).

## Test (poori suite, VM, offline)

- Python **140/140 file PASS**: parallel run mein 135/140 tha —
  3 timeout (laneE, song_factory_bulk2, song_two_mp4) sequential
  dobara PASS (110s / 65s / ~221s, CI 300s seema ke andar), aur
  2 asal fail (frontend_backend_milan, tab_qa_backend) fixture
  sudhaar ke baad PASS (15/15, 47/47).
- JS **13/13 file PASS** (mercury-bughunt B9 pehle fail tha —
  `saveAIQueue` return value Claude lane mein ud gaya tha, wapas
  joda, 18/18 PASS).
- Secret scan exit 0 (chotu-brain draft/test ke nakli gsk_ fixture
  AA-fake roop mein kiye). `app.js`/`deploy/app.js` byte-identical.

## Kya juda (10 draft)

1. **media_probe output-proof**: format_name exact token, bina
   codec_type/attached_pic string fail, malformed rotation fail,
   nb_frames missing/static fail, profile allowlist + level ≤51,
   channels 1–2, sample_rate 16000–192000, start_time >1s fail,
   mean_volume < −50dB fail (seam ke baad dobara jaanch).
   Asal purani 2 MP4 naye probe par PASS.
2. **shadow_evidence**: khaali chain invalid, duplicate/out-of-order
   day, PASS+repeat/posting append par ValueError, payload
   repeat/posting caller ke 0 se nahi chhupte, khaali approval
   hamesha FAIL, secret quota-key band + value redact.
3. **meta_token_refresh**: control/bidi secret invalid, NaN
   expires_in band, error-field response fail, galat/naive now par
   refresh nahi, write_env_file sakht, --check+--write-env-file error.
4. **youtube_auth**: PKCE S256 har login mein, token printable
   ASCII, port 0/leading-zero reject, duplicate JSON key reject,
   web redirect loopback-only, callback junk/favicon se nahi
   marta, identity record store ke baad.
5. **channel_manifest**: naive datetime IST (16 Dec shaam taala
   khulne wala bug band), garbage today/now fail-closed,
   malformed destinations approval "", nightly_quota 0 sach mein 0,
   novelty str() coercion band, asset_register fail-closed.
6. **audio_novelty**: strict fp, blocked call state mutate nahi,
   malformed registry fail-closed, idempotent same job+role,
   cap per job/role 3 + kul 5000 waiting (eviction kabhi nahi),
   symlink audio reject. Duration tolerance ek hop 0.25s rakhi
   (draft 0.05s apne hi fp reject kar deti thi).
7. **edge_tts_tunnel**: proxy sirf http://host[:port], CONNECT
   extra-bytes/nakli status fail-closed, voice/rate/pitch
   fullmatch, frame max_size 4MB, exact Path line parse.
   Valid IPv6 literal allow (zone reject); ZWNJ/ZWJ sirf
   Devanagari ke paas allow (Hindi conjunct na toote).
8. **media_novelty**: mirror/flip/rot180/invert repeat blocked
   (≤7 hash, purani 3-hash entry bhi pakdi), EXIF transpose,
   solid thumbnail same rang bina sha blocked, legacy solid bina
   rang owner review, cross-kind review, animated reject.
9. **shadow_day_runner**: duplicate id dedupe (fake 21 same-id
   PASS ab FAIL), malformed date window se bahar, sakht ISO date,
   deep copy, owner-report injection band, quota sanitize,
   warning cap/summary (2 example + kul ginati).
10. **chotu_brain**: secret scrub sawal/evidence/answer/provider
    sab par (space-wali labelled value bhi, digit lazmi),
    build_prompt khud scrub + delimiter wrapper, queue cap 200,
    duplicate id ek baar, punctuation-only sawal bina LLM call.
    Nightly aiQueue wiring barkarar.

## Claude ki output kamiyan (docs/CLAUDE-IMPLEMENT-15DEC.md)

Pehle wali lane mein code mein aa chuki thi, is batch ki suite
mein verify hui:

- Remote read-back saboot: upload ke baad bucket list se object +
  size milan, na mile toh READY nahi (premature READY band).
- Approval-pending pakka record: exact SHA/bytes/bucket/path/
  rights/probe/remote_verified state mein persist.
- Chotu queue sync poora raasta: db.aiQueue cloud sync → nightly
  jawab → app. Queue khaali ho toh LLM quota nahi jalta.
- Laptop render band: make_reel.py bhi opt-in guard ke peeche,
  kul 22 purani script.
- Schema hardening note schema.sql mein (signup band ka raasta).

## Suite se pakde sudhaar (fixture, gate dheela nahi)

- 6 test file ke solid-teal nakli media fixture textured kiye
  (media_novelty gate sahi rok raha tha) aur nakli uploader mein
  remote_verified proof joda: apply_batch8, generate_lifecycle,
  working_reel_proof, song_two_mp4, frontend_backend_milan,
  tab_qa_backend.
- posting_plans date-only fixture explicit datetime kiye
  (phase7_batch12, posting, posting_batch3, backend_def).
- Shadow probe/laneD fixture: duplicate-append assertRaises,
  21 distinct fingerprint, ready ginati.
- saveAIQueue return value wapas (B9 contract).

## Behaviour owner ko batana hai

- Transform ki hui repeat photo/audio ab blocked; solid thumbnail
  wahi rang repeat blocked, purani solid entry review maangegi.
- nb_frames missing/static MP4 aur mean < −50dB ab fail —
  asal Remotion/Kaggle render par calibration baaki, kuch asal
  render ruk sakte hain.
- Malformed destinations wale post ka approval banta hi nahi,
  re-approval lagega; normal hash waisa hi.
- GENERATION_JOBS_LIMIT=0 ab sach mein 0 job.
- Secret wala Chotu sawal scrub hokar hi LLM ko jayega;
  sirf-akshar space-password (bina digit) ab bhi nahi katega.
- Ambient proxy mein path/query/userinfo ho toh TTS fail-closed.
- YouTube login ab PKCE ke saath; web client loopback bina reject.

## NOT VERIFIED

- Asal output: batch 18/19 ke baad video Approval tak, gaana do
  MP4 tak, Chotu live jawab/awaaz — sab baaki, Rishabh ke kadam
  CLAUDE-IMPLEMENT report mein hain (nightly run, ace-song run,
  Supabase signup band, repo private kaam khatm hote hi).
- Live Supabase read-back shape, live Meta/Google/Telegram/Edge
  TTS/LLM, Windows laptop, phone/browser playback.
- Threshold calibration asal media/audio par (mean −50dB,
  novelty 0.80/0.55, solid_color exact-match).
- Asal 7-din shadow run NOT EXECUTED.

## Badli files (laptop copy ke liye)

Pipeline (10): media_probe, shadow_evidence, meta_token_refresh,
youtube_auth, channel_manifest, audio_novelty, edge_tts_tunnel,
media_novelty, shadow_day_runner, chotu_brain.
Claude lane (pehle se): supabase_sync, generation_jobs,
nightly_run, legacy_guard, make_reel, app.js, deploy/app.js,
schema.sql.
Naye test (11): media_probe_output_proof, shadow_evidence_
hardening, meta_token_refresh_hardening, youtube_auth_hardening,
channel_manifest_hardening, audio_novelty_hardening,
edge_tts_tunnel_hardening, media_novelty_hardening,
shadow_day_runner_hardening, chotu_brain_hardening,
claude_implement (sab _15dec).
Fixture test badle: shadow_evidence_15dec, laneD, phase7_batch12,
posting, posting_batch3, backend_def, apply_batch8,
generate_lifecycle, working_reel_proof, song_two_mp4,
frontend_backend_milan, tab_qa_backend, media_host_hardening,
legacy_guard, apply_batch7, batch15_laneD.
Report: ye file + docs/CLAUDE-IMPLEMENT-15DEC.md.
