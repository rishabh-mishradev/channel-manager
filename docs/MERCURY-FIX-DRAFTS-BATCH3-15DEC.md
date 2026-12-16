# Mercury fix-drafts batch-3 (15 Dec 2026, 01:35 IST jaanch)

Kul token: 24,228 (pehli sanyukt koshish length par khaali) + 10,246 (supabase CAS) + 28,790 (app.js XSS) = 63,264. Kuch apply/post nahi hua, posting taale band.

## A. app.js XSS (excerpt 460-670)

AUDIT (excerpt lines 460–670)
REAL SINKS
- L473, L513: `p.scheduleDate`, `p.scheduleTime` raw in innerHTML text.
- L474, L655: `p.posted_url` href is `esc()`-ed but `javascript:` scheme still allowed.
- L477–483, L520–522, L598–603, L658–660: `p.id`/`r.id` in inline `onclick` JS strings; `esc()` alone does not protect JS context.
- L638, L640: nightly `label` from `Object.entries(a.channels)` keys is unescaped.

HARMLESS CONSTANTS / NUMBERS
- L470: `STAGE_HI[st]`, `items.length`.
- L473/513/595: `CHANNELS[...].name`, `PLATFORM_HI[...]` lookup constants.
- L474/655: `views`, `flops`, `likes`, `shares`, etc. numeric fields; `verdict(p)` static.
- L474/514/596/656: already-escaped title/script/description/caption/status/error/note fields.
- L646/648: `a.range`, `nightlyPackBuilt`, `wf.note`, `v.source` already escaped.
- L475/516: `rightsTag()` / `mediaPlayerHTML()` helper internals not in excerpt; not changed.

PATCH
```js
// after line 83
const safeUrl = u => /^(https?:|mailto:|tel:|#)/i.test(String(u || "").trim()) ? String(u).trim() : "";
const jsStr = id => esc(JSON.stringify(String(id ?? "")));
```

```js
// L473, L513
${p.scheduleDate?` • ${esc(p.scheduleDate)} ${esc(p.scheduleTime||"")}`:""}
```

```js
// L474, L655
${p.posted_url?`<br>Posted: <a href="${esc(safeUrl(p.posted_url))}" target="_blank" rel="noopener">${esc(p.posted_url)}</a>`:""}
```

```js
// L477-483 pipeline buttons
onclick="stepPost(${jsStr(p.id)},-1)"
onclick="stepPost(${jsStr(p.id)},1)"
onclick="generateForPost(${jsStr(p.id)},'reel')"
onclick="generateForPost(${jsStr(p.id)},'song_reel')"
onclick="generateForPost(${jsStr(p.id)},'thumbnail')"
onclick="copyPostPack(${jsStr(p.id)})"
onclick="delPost(${jsStr(p.id)})"
```

```js
// L520-522 approval buttons
onclick="approvePost(${jsStr(p.id)})"
onclick="movePost(${jsStr(p.id)},'SCRIPT')"
onclick="movePost(${jsStr(p.id)},'IDEA')"
```

```js
// L598-603 reply buttons
onclick="autoDraft(${jsStr(r.id)})"
onclick="copyReply(${jsStr(r.id)})"
onclick="editReply(${jsStr(r.id)})"
onclick="approveReply(${jsStr(r.id)})"
onclick="doneReply(${jsStr(r.id)})"
```

```js
// L658-660 analysis buttons
onclick="fillMetrics(${jsStr(p.id)})"
onclick="markFlop(${jsStr(p.id)})"
onclick="markWinner(${jsStr(p.id)})"
```

```js
// L638, L640 nightly card
if(v.error) return `<div class="meta">${esc(label)}: ${esc(v.error)}</div>`;
return `<div class="meta">${esc(label)}: ${rows!==null?rows+" row aaya":"data aaya"}${v.source?" ("+esc(v.source)+")":""}</div>`;
```

TEST
```js
// Fails before, passes after.
db.posts = [{
  id: "x' onclick='alert(1)", status: "IDEA", channel: "ig", platform: "ig",
  title: "t", script: "s", views: 0, flops: 0,
  scheduleDate: "<img onerror=alert(1)>", scheduleTime: "",
  posted_url: "javascript:alert(1)", rights: "ok"
}];
const html = renderPipeline();
assert(!/onclick="stepPost\('x' onclick='alert\(1\)'/.test(html));
assert(!/href="javascript:/i.test(html));
assert(!html.includes("<img onerror=alert(1)>"));
```
### Muse verification (asal code)
- scheduleDate/scheduleTime raw innerHTML (473, 513): PAKKA. _cleanPost (line ~120) sirf String() karta hai, format jaanch nahi — state se aaya "<img onerror>" chalega. esc() patch sahi.
- nightly label (638/640, Object.entries(a.channels) ki key): PAKKA unescaped.
- onclick p.id/r.id: Mercury ka daava aadha galat — isCleanId (line 85, ^[A-Za-z0-9_-]{1,64}$) + cleanId har load/migrate par id saaf karta hai (118, 212, 222), isliye quote-breakout load raaste se nahi hota. jsStr defense-in-depth hai, zaroori fix nahi.
- posted_url javascript:: GALAT — _cleanPost line 137 posted_url:safeMediaUrl() se guzarta hai; safeMediaUrl (143) sirf https/blob/relative deta hai, javascript: khaali ho jata hai. Naya safeUrl banana duplicate hoga.
- numeric fields harmless: SAHI — _cleanPost +x.views||0 se coerce karta hai.

## B. supabase CAS

```
--- a/supabase_sync.py
+++ b/supabase_sync.py
@@ -1,3 +1,4 @@
 # __init__: add one attr (somewhere after other attrs are set)
+        self._fetched_updated_at = None
 
@@ -211,12 +212,21 @@ def _resolve_row(self):
         if self.row_source == "env":
             rows = self._get_rows(
                 {"id": f"eq.{self.state_id}",
                  "select": "id,data,updated_at"})
-            data = rows[0].get("data") if rows else None
-            self._fetched_data = data if isinstance(data, dict) else {}
+            if rows:
+                self._fetched_data = rows[0].get("data")
+                self._fetched_updated_at = rows[0].get("updated_at")
+            else:
+                self._fetched_data = {}
+                self._fetched_updated_at = None
+            if not isinstance(self._fetched_data, dict):
+                self._fetched_data = {}
             return
         rows = self._get_rows(
             {"select": "id,data,updated_at",
              "order": "updated_at.desc"})
         self.state_id, self.row_source, data = pick_state_row(rows)
         self._fetched_data = data if isinstance(data, dict) else {}
+        self._fetched_updated_at = None
+        for r in rows:
+            if r.get("id") == self.state_id:
+                self._fetched_updated_at = r.get("updated_at")
+                break
 
@@ -232,16 +242,27 @@ def upsert(self, state):
         # Bina fetch ke bhi galat row par nahi: pehle row pakki karo.
         self._resolve_row()
-        body = json.dumps(
-            {"id": self.state_id, "data": state,
-             "updated_at": _now_iso()}).encode()
-        status, text = self.opener(
-            "POST", f"{self.url}/rest/v1/app_state",
-            self._headers({"Prefer": "resolution=merge-duplicates,"
-                                     "return=minimal"}), body)
+        now = _now_iso()
+        if self._fetched_updated_at is not None:
+            sid = urllib.parse.quote(str(self.state_id))
+            ts = urllib.parse.quote(str(self._fetched_updated_at))
+            url = (f"{self.url}/rest/v1/app_state?id=eq.{sid}"
+                   f"&updated_at=eq.{ts}")
+            body = json.dumps({"data": state, "updated_at": now}).encode()
+            status, text = self.opener(
+                "PATCH", url,
+                self._headers({"Prefer": "return=representation"}), body)
+            if status != 200:
+                raise RuntimeError(redact(
+                    f"app_state likhna fail HTTP {status}: {text[:200]}",
+                    self.env))
+            if not json.loads(text or "[]"):
+                # updated_at badal gaya -> dusra writer jeet gaya.
+                return {"ok": False, "conflict": True, "status": status}
+            return {"ok": True, "status": status}
+
+        # Pehli baar: row abhi nahi hai -> INSERT. Agar koi aur pehle
+        # daal de (409) toh conflict — overwrite nahi karte.
+        body = json.dumps(
+            {"id": self.state_id, "data": state,
+             "updated_at": now}).encode()
+        status, text = self.opener(
+            "POST", f"{self.url}/rest/v1/app_state",
+            self._headers({"Prefer": "return=minimal"}), body)
+        if status == 409:
+            return {"ok": False, "conflict": True, "status": status}
         if status not in (200, 201, 204):
             raise RuntimeError(redact(
                 f"app_state likhna fail HTTP {status}: {text[:200]}",
                 self.env))
         return {"ok": True, "status": status}
```

**Test (fails before fix, passes after):**

```python
import json
from supabase_sync import SupabaseSync

class FakeOpener:
    def __init__(self):
        self.calls = []
        self.server_updated_at = "2025-01-01T00:00:00+00:00"
    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, headers, body))
        if method == "GET":
            return 200, json.dumps([{
                "id": "job-1", "data": {"a": 1},
                "updated_at": self.server_updated_at}])
        if method == "PATCH":
            return 200, "[]"          # CAS miss -> conflict
        if method == "POST":
            return 201, "[{}]"
        return 405, ""

def test_upsert_does_not_clobber_concurrent_write():
    op = FakeOpener()
    sync = SupabaseSync(key="k", url="https://supabase.local",
                        env={"SUPABASE_SERVICE_ROLE_KEY": "k"},
                        opener=op)
    st = sync.fetch()                  # GET row (updated_at=old)
    assert st == {"a": 1}
    op.server_updated_at = "2025-01-02T00:00:00+00:00"  # concurrent write
    res = sync.upsert({"a": 2})
    assert res["conflict"] is True     # must not overwrite
    # only GET + PATCH issued; no fallback POST/overwrite
    assert [c[0] for c in op.calls] == ["GET", "PATCH"]
```

**Breakage risks**

- Callers that previously relied on idempotent upsert (row changed between fetch and write) now get `conflict: True`; they must fetch again and retry, or the sync step will abort.
- PATCH with `updated_at` filter requires PostgREST RLS to allow `WHERE updated_at = …`; if RLS blocks, PATCH returns 403 and upsert raises.
- `updated_at` values must round-trip exactly — Postgres could normalize (e.g., add `+00:00`); we use the exact fetched string, so safe unless server reformats on write (then conflict may spuriously trigger; retry loop handles).
- First-write now uses plain POST; an insert racing another writer returns 409. Conflict (previously merge-duplicates would silently merge). This is intentional but changes behavior for concurrent first-writes.
- `pick_state_row` must leave `state_id` matching one of the fetched rows' `id`; otherwise `_fetched_updated_at` stays None and we fall back to POST (which with no row still works, but with a row it could 409 instead of CAS — safe, not lossy).
### Muse verification (asal code)
- Disha sahi: PATCH id+updated_at eq, return=representation, khaali = conflict, pehli baar plain POST + 409 conflict.
- KHAMI 1: safal PATCH ke baad _fetched_updated_at = now update nahi kiya. nightly_run ek hi client par baar-baar upsert karta hai (220, 237, 253, 313) — dusri upsert purane timestamp se PATCH karegi, khaali milega, conflict, sync rukega. Patch mein cache update lazmi.
- KHAMI 2: conflict return caller jaanchta hi nahi (nightly 220/313 aur on_status lambda result phenk dete hain) — conflict chup-chaap no-write ban jayega. Caller par retry/raise lazmi.
- KHAMI 3: test galat class par hai — asal class SupabaseState(env, opener) hai, SupabaseSync(key=,url=) nahi; env mein SUPABASE_URL bhi chahiye. Test as-is chalega hi nahi.
- RLS wala risk galat: nightly service_role se likhta hai, RLS bypass hota hai.
- pick_state_row legacy-fallback-new (koi row nahi) par _fetched_updated_at None -> POST insert sahi raasta hai.
