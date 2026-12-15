## 1. Data Model

**Enums**
| Enum | Values |
| :--- | :--- |
| `ReelStatus` | `IDEA`, `SCRIPT`, `MAKING`, `READY`, `APPROVED`, `POSTED`, `ANALYSED`, `IMPROVE` |
| `LeadStage` | `NEW`, `DEMO`, `PRICE`, `ADVANCE`, `LIVE`, `MAINTENANCE` |
| `RightStatus` | `GREEN`, `YELLOW`, `RED` |
| `ShayariUsage` | `UNUSED`, `USED` |
| `PapaLeadStatus` | `NEW`, `CONFIRMED`, `SENT_TO_PAPA`, `DEAD` |
| `ChannelKey` | `RAMTECH`, `SNAP`, `EDITING` |

**Core Entities**

| Entity | Field | Type | Notes |
| :--- | :--- | :--- | :--- |
| `user` | `id` | uuid PK | Supabase auth user ID |
| | `timezone` | text | default `Asia/Kolkata` |
| | `backup_codes` | text[] | encrypted |
| `channel` | `id` | uuid PK | |
| | `key` | `ChannelKey` | unique |
| | `name` | text | RamTech Labs, SnapBakchod, FrameWala |
| | `weekly_target` | int | sum = 24 |
| `reel` | `id` | uuid PK | client-generated |
| | `channel_id` | fk | |
| | `status` | `ReelStatus` | |
| | `idea` | text | |
| | `script` | text | |
| | `media_url` | text | Supabase Storage path |
| | `caption` | text | |
| | `hashtags` | text[] | |
| | `rights_checklist` | jsonb | `{track, source, status}` |
| | `posted_at` | timestamptz | |
| | `analytics` | jsonb | plays, saves, shares |
| | `flop_count` | int | increments on 3x flop |
| | `updated_at` | timestamptz | conflict resolution basis |
| `shayari` | `id` | uuid PK | |
| | `text_devanagari` | text | |
| | `text_hinglish` | text | |
| | `mood_tags` | text[] | e.g. `romantic`, `sad`, `funny` |
| | `is_original` | bool | |
| | `originality_date` | date | |
| | `usage_status` | `ShayariUsage` | |
| | `used_in_reel_id` | fk | nullable |
| `rights_flag` | `id` | uuid PK | |
| | `reel_id` | fk | |
| | `track_name` | text | |
| | `source` | text | e.g. Suno free |
| | `status` | `RightStatus` | GREEN/YELLOW/RED |
| `ramtech_lead` | `id` | uuid PK | |
| | `name` | text | privacy-gated |
| | `company` | text | privacy-gated |
| | `phone` | text | privacy-gated, never sent to AI |
| | `stage` | `LeadStage` | |
| | `followup_day` | int | 0/1/3/7/14 |
| | `last_followup_at` | timestamptz | |
| | `is_dead` | bool | |
| | `dead_reason` | text | required if `is_dead` |
| | `total_amount` | numeric | INR |
| | `advance_amount` | numeric | must be >=50% of total |
| `papa_lead` | `id` | uuid PK | |
| | `name` | text | |
| | `city` | text | |
| | `material_type` | text | AC-jali, scrap, etc. |
| | `quantity` | int | |
| | `has_photos` | bool | |
| | `lead_score` | int | 1-100 |
| | `status` | `PapaLeadStatus` | |
| | `commission_rate` | numeric | never rendered in UI |
| `followup_task` | `id` | uuid PK | |
| | `parent_type` | text | `ramtech` / `papa` |
| | `parent_id` | uuid | |
| | `scheduled_at` | timestamptz | |
| | `completed_at` | timestamptz | nullable |
| `ai_quota` | `id` | text PK | provider name |
| | `used_tokens` | bigint | |
| | `limit_tokens` | bigint | |
| | `reset_at` | timestamptz | |

## 2. Reel Pipeline + Weekly Quota

**State Machine (Directed Transitions)**

```
IDEA -> SCRIPT -> MAKING -> READY -> APPROVED -> POSTED -> ANALYSED -> IMPROVE
  ^                              |        |                            |
  |_____________________________|        |____________________________|
         (new angle/rewrite)            (change one thing -> SCRIPT)
                  |                                    |
                  └──────── READY -> MAKING (rework) ←─┘
```

**Guard rules**
- `ANALYSED -> IMPROVE` loops only on flop 3x (stops format) or winner (spawns 3 new `IDEA` rows).
- `IMPROVE` can lead to `IDEA` (new angle) or `SCRIPT` (change one thing).

**Weekly Quota Split (Total = 24)**

| Channel | Target/Week | Rationale |
| :--- | :--- | :--- |
| SnapBakchod | 12 | Reach & identity |
| FrameWala | 6 | Booking/advance viral cuts |
| RamTech Labs | 6 | Authority/lead gen |
| **Total** | **24** | |

## 3. Multi-AI Routing Table

| Task | Primary | Fallback 1 | Fallback 2 | Privacy Gate |
| :--- | :--- | :--- | :--- | :--- |
| Reel idea generation | Groq (Llama 3.3) | Gemini Flash | GLM-4 | None – public dataset |
| Script drafting | Gemini Flash | Groq | OpenRouter (GPT-4o mini) | None |
| Shayari Hinglish refinement | Gemini | GLM-4 | Groq | None |
| Caption + hashtags | Groq | Gemini | OpenRouter | None |
| FrameWala cut suggestions | NVIDIA NIM | OpenRouter | Groq | None (media only) |
| Reel analytics review | Mercury (until 28-Dec-2026) | Gemini | GLM-4 | None |
| Lead email drafting | **HEURISTIC ONLY** | N/A | N/A | Blocks any online call if PII present |

**Quota handling**
- Every provider call checks `used_tokens / limit_tokens`.
- `>= 90%`: dashboard warning toast.
- `>= 100%`: auto-advance to next fallback in table.
- Privacy gate: if payload contains `phone regex`, `bank regex`, or `company name`, bypass API entirely and run local template rules.

## 4. Cloud Sync Design (Free Stack)

**Stack**
- Hosting: Vercel/Cloudflare Pages (static build).
- Backend/DB: Supabase Free (Postgres + Auth + Realtime + Storage).
- Frontend: React + Dexie.js (IndexedDB).

**Sync Flow**
1. On load: pull all tables into IndexedDB. Subscribe to Supabase Realtime for row changes.
2. Local writes: write to IndexedDB with `dirty=true`. Generate `uuid` client-side.
3. On reconnect: flush `dirty` rows via REST API.
4. Conflict rule: **Last-Write-Wins by `updated_at`**, but local `dirty` rows always win over stale remote (single-user, safe). Remote rows with newer `updated_at` override local clean copies.

**Offline guarantees**
- Full CRUD available offline. Reel media uploads queue, upload on reconnect.
- Toast "Changes queued offline" when disconnected.

## 5. Security Checklist

- [ ] **Auth**: Supabase Auth (email + password + TOTP 2FA required).
- [ ] **Backup codes**: Generate 10 single-use recovery codes; store in Bitwarden + printed copy.
- [ ] **No secrets in code**: Use `VITE_SUPABASE_ANON_KEY` only. `service_role` key never leaves backend.
- [ ] **Papa phone**: Encrypt (AES-GCM) at rest. Decrypt only inside Supabase Edge Function when sending WhatsApp summary. Never returned to frontend.
- [ ] **RLS**: Enable Row Level Security on all tables; policy `auth.uid() = 'fixed_user_id'`.
- [ ] **CORS**: Restrict to your domain.
- [ ] **No credit card**: No payment module exists; no card data collection possible.
- [ ] **HTTPS**: Enforced by hosting platform; add CSP headers.
- [ ] **Rate limiting**: Apply to auth endpoints (Supabase built-in).

## 6. 15 Acceptance Tests (v1)

1. **Login**: Correct credentials log in; wrong shows error; 2FA code verified.
2. **Seed channels**: New user auto-creates `RAMTECH`, `SNAP`, `EDITING` with targets 6/12/6.
3. **Offline creation**: Create Reel while offline → status `IDEA`, appears in local list.
4. **Sync**: Reconnect → offline reel rows in Supabase without page refresh.
5. **Approval Inbox**: Lists `READY` reels with caption + rights checklist preview.
6. **Approve action**: Sets status `APPROVED` and schedules post date.
7. **Change action**: Moves Reel back to `SCRIPT` status.
8. **Rights red block**: Reel with red rights shows "Unmonetizable" banner; posting disabled.
9. **Shayari Bank**: Add Devanagari+Hinglish; filter by mood `funny` returns correct row.
10. **Shayari usage**: Attach to Reel → status `USED`, hidden from unused list.
11. **Lead advance rule**: At `PRICE`, entering advance <50% blocks transition to `ADVANCE` with error.
12. **Dead lead**: Attempt to set `is_dead` without reason → validation error.
13. **Follow-ups**: Completing a stage creates tasks at Day 0/1/3/7/14 seeded in Dashboard.
14. **Papa send**: Confirm PapaLead → "Send to Papa" button invokes mock Edge Function → 200 OK; Papa phone never visible in DOM.
15. **AI quota switch**: Mock Groq quota at 100% → next idea request auto-routes to Gemini without error. Verify a dummy phone number in prompt triggers local heuristic, no external API call made.