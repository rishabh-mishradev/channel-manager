> Muse-verify (16 Dec ~04:52 IST): asal bug reproduce kiya — approval_records khaali par publish_decision instagram rokta hai, poster zero, ledger khaali, par overall status "attempted" jhooth tha. Mercury draft (3,048 completion token, finish=stop) ka root-cause sahi, par detection galat tha: status kabhi "persist_blocked" hota hi nahi (blocked + persist_blocked marker hai), variable naam bhi asal code se alag, aur saare-blocked wala niyam genuine poster-blocked fail ko bhi badal deta. Sudhaar karke apply: publish_decision-blocked entry mein publish_blocked marker (persist_blocked jaisa), final status block mein all-(persist_blocked ya publish_blocked) -> "blocked", mixed already-posted+publish_blocked partial barkarar, genuine fail attempted barkarar. Test pipeline/tests/test_cycle64_publish_blocked_16dec.py 10/10 PASS + Cycle63/62/61/60 regression PASS. Live post NOT VERIFIED, post/push/deploy nahi, posting 17 Dec + Rishabh final OK tak band.

## Mercury draft (jaisa aaya)

**Root cause:** Final status logic only checks for `persist_blocked` to decide overall `"blocked"`. Platforms blocked by `publish_decision` set `status: "blocked"` but are ignored by this check, so when all effective platforms are blocked this way, zero successes occur and the code incorrectly falls into the `"attempted"` branch.

**Minimal patch (diff):**
```diff
-        elif all(entry[p].get("status") == "persist_blocked" for p in effective_plats):
+        elif all(entry[p].get("status") in ("blocked", "persist_blocked") for p in effective_plats):
```

**Detection method decision:** Use the existing structured `status` field (`"blocked"`) rather than parsing error strings or adding a new marker, because it's already present, robust against message changes, and requires no additional state.

**Test cases:** all-publish-blocked -> blocked; mixed already-posted+publish-blocked -> partial; genuine poster fail -> attempted; dry-run -> dry-run; Cycle62 effective-empty -> blocked; Cycle63 all-persist-blocked -> blocked; all-posted -> posted.
