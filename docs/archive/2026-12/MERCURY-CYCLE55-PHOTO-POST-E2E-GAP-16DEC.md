# Mercury Cycle55 — photo_post end-to-end gap audit (16 Dec 2026 ~04:02 IST)

> Muse-verify: Mercury verdict NOT-READY sahi disha mein, par diff draft JSX mein hai — app.js template-literal hai, as-is apply NAHI hoga. Gap2 UNKNOWN Muse ne suljhaya: run_job (generation_jobs.py:1742) generic primary upload done result par chalta hai, media_url wahi set hota hai (1772) — photo_post alag upload nahi chahiye, par live run abhi bhi NOT VERIFIED. Gap1 asal hai: Approval preview video-kendrit hai, jpg ke liye img preview chahiye — agla kadam Muse apply+test, ek aur draft nahi.

**1) Gap List (blocking pehle):**  
- **Gap 1 (Blocking, known):** Approval `media_url` par `<video>` preview dikhata hai (line ~871) — photo_post jpg ke liye `<img>` chahiye.  
- **Gap 2 (Blocking, UNKNOWN):** Upload step photo_post ke liye — `_done` ka local `out_path` se `media_url` kaise banta hai, verify karo. Exact file: `pipeline/generation_jobs.py` (grep `upload` ya `media_url` assignment) aur `pipeline/supabase_sync.py` (`apply_job_result`).  
- **Gap 3 (Unknown):** Approval fingerprint/SHA photo ke liye — facts mein nahi diya, UNKNOWN.

---

**2) Sabse pehle gap (Gap 1) ka exact diff draft:**  
```diff
// app.js line ~871 (current)
- {hasMedia && <video src={safeMediaUrl(media_url)} controls />}
+ {hasMedia && (media_url.match(/\.(jpe?g|png|gif|webp)$/i) 
+   ? <img src={safeMediaUrl(media_url)} alt="photo preview" style={{maxWidth:'100%'}} /> 
+   : <video src={safeMediaUrl(media_url)} controls />)}
```
> Note: Exact variable names (e.g., `hasMedia`, `safeMediaUrl`) facts se confirmed hain; extension regex draft hai.

---

**3) Tests ki list:**  
- Unit test: `_run_photo_post` se `out_path` exist karta hai aur `_done` call hota hai.  
- Integration test: photo_post job run karke `result.media_url` set hai (pehle upload gap verify karo).  
- UI test: Approval page par jpg ke liye `<img>` render hota hai (video nahi).  
- Fingerprint/SHA test: agar implement kiya toh, photo ka hash compute aur `seen_hashes` se compare.

---

**4) Verdict: NOT-READY**  
(Kyunki Gap 1 ka fix chahiye, aur Gap 2 (upload) UNKNOWN hai — verify karne ke baad hi READY hoga.)