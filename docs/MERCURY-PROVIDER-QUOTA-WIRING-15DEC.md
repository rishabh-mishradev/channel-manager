# Mercury draft — PROVIDER-QUOTA-WIRING — 15 Dec 2026

> Raw Mercury draft (low, ek-ek). Asal code apply NAHI. Apply lane asal code se verify karke, invented hissa reject karke jode.

Gap: provider_quota.py bana hai par generation caller mein wired nahi (sirf shadow_evidence reference). Quota-aware route chunav generation_jobs mein surakshit jodne ka draft do: free route hi, quota khatm toh rukna bill nahi, fail-closed.

---

## 1) Channel Manager draft

```json
{
  "channels": {
    "snap_bakchod": {
      "posting_enabled": false,
      "posting_not_before": "2026-12-17T00:00:00Z",
      "auth": "none",
      "payment_path": "none",
      "device_storage_access": "none"
    },
    "ramtech_labs": {
      "posting_enabled": false,
      "posting_not_before": "2026-12-17T00:00:00Z",
      "auth": "none",
      "payment_path": "none",
      "device_storage_access": "none"
    },
    "framewala_final": {
      "posting_enabled": false,
      "posting_not_before": "2026-12-17T00:00:00Z",
      "auth": "none",
      "payment_path": "none",
      "device_storage_access": "none"
    }
  }
}
```

**Notes:** Posting band till 2026-12-17; `posting_enabled=false` means koi post bahar nahi jayega. Koi secret/credential field nahi manga gaya, koi card/bill/payment integration nahi, koi phone/laptop storage read nahi.

---

## 2) Quota-aware route selection draft (generation_jobs)

### Jad ki wajah (saboot)
`provider_quota.py` mein `pick_route` contract hai (free routes, fail-closed, strict boolean availability), par generation caller (`nightly_run.py`) usse call nahi karta — sirf `shadow_evidence` reference hai jo live quota state collect karta hai par routing mein use nahi hota. Nateeja: jobs quota check kiye bina dispatch hoti hain → free quota khatm hone par bhi dispatch, ya paid route fallback ka risk (billing), aur "quota khatm toh rukna" rule toot-ta hai.

### Code badlav (sketch — asal naam se)
```python
# generation_jobs/nightly_run.py (caller)
from provider_quota import pick_route, ROUTES_BY_KIND, READY_STATUS

_KIND_MAP = {"thumbnail": "image"}   # thumbnail FLUX = image routes

def _build_availability(kind):
    """Free canonical routes ka live quota state -> {route: strict bool}.
    shadow_evidence probe ab yahan wired hai; paid routes kabhi nahi."""
    avail = {}
    for route in ROUTES_BY_KIND.get(kind, []):
        try:
            avail[route] = _shadow_evidence.probe_free_quota(route) is True
        except Exception:
            avail[route] = False          # fail-closed: unknown = unavailable
    return avail

def _dispatch_quota_aware(job):
    kind = _KIND_MAP.get(job.kind, job.kind)
    decision = pick_route(kind, _build_availability(kind))
    if decision["status"] != READY_STATUS:
        # fail-closed: job queued hi rahega; koi paid fallback nahi, billing nahi
        job.generation_status = "queued"
        job.wait_state = decision["status"]
        job.wajah = decision.get("wajah")
        return False
    route = decision["route"]            # sirf free canonical route
    # ... dispatch via route (song: lyrics-block / ek-raat-ek gaana preserve)
```

### Tests
1. `pick_route("song", {"kaggle": True})` → ready, route=`kaggle`.
2. `pick_route("image", {"cloudflare_flux": False, "zhipu": False})` → `WAITING_FOR_FREE_QUOTA`, route=None, wajah.
3. Strict boolean: `{"cloudflare_flux": 1}` → waiting (truthy reject).
4. Non-dict `available` → waiting (fail-closed).
5. Thumbnail → image mapping; sirf `cloudflare_flux`/`zhipu` possible.
6. Caller: quota khatm → job queued rehta hai, dispatch nahi, billing nahi.
7. Probe exception → available=False → waiting (fail-closed).
8. Paid route `available` mein kabhi nahi aata → `pick_route` kabhi paid nahi deta.

### Behaviour badlav (owner)
- **Pehle:** quota check ke bina dispatch; free quota khatm par bhi chalta tha / paid risk.
- **Ab:** sirf free routes; quota khatm → job intezaar (queued), koi billing nahi; unknown quota → fail-closed waiting.
- Song: ek-raat-ek gaana, lyrics-block, quota khatm par fallback nahi — sab preserve.
- Image/thumbnail: sirf photo-quality (Cloudflare/Zhipu); Pollinations/OVH kabhi nahi.

### NOT VERIFIED
Yeh draft hai; live system par test nahi hua. `pick_route` contract module docstring ke hisaab se liya; `record_usage`/`check_group_available` shown snippet mein nahi the, isliye wired nahi kiye. Shadow probe ka exact naam/interface verify karna hoga.
