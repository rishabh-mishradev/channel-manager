# Mercury draft — KAGGLE-MODEL-CACHE — 15 Dec 2026

> Raw Mercury draft (low, ek-ek). Asal code apply NAHI. Apply lane asal code se verify karke, invented hissa reject karke jode.

Gap: Kaggle ACE model har session phir download hota hai. Dataset cache se reuse ka draft: datasetDataSources wiring, cache miss par purana raasta, quota suraksha, auto-band barkarar.

---

# Channel Manager Draft — ACE Model Dataset Cache Reuse

## 1) Jad ki wajah (root cause proof)

**Saboot:** Push payload (line 323) mein `"datasetDataSources": []` — khaali. Notebook `ace_kaggle.ipynb` ko ACE model har session mein khud download karna padta hai. Kaggle har run naye container mein karta hai; downloads persist nahi hote. Isliye har session wahi heavy download dobara hota hai — time + quota dono waste.

## 2) Code badlav ka saaf sketch

**Payload change (line 323):**

```python
# pehle:
"datasetDataSources": [],

# baad mein:
"datasetDataSources": ([{
    "datasetId": env["ACE_MODEL_DATASET_ID"],
    "datasetVersionId": env["ACE_MODEL_DATASET_VERSION"],
}] if env.get("ACE_MODEL_DATASET_ID") else []),
```

**Notebook logic (`ace_kaggle.ipynb` mein, model load se pehle):**

```python
if os.path.exists("/kaggle/input/ace-model"):
    # dataset mounted → wahan se load, download skip
else:
    # cache miss → purana download raasta
    # quota fail → clear error, nakli gaana nahi
```

**Auto-band cell:** bilkul waisa hi, koi badlav nahi.

## 3) Test list

1. `ACE_MODEL_DATASET_ID` set → payload mein dataset source populated.
2. Unset → `[]`, purana behaviour.
3. Push success → response mein `id`/`version` hai.
4. Dataset mounted → notebook download skip karta hai.
5. Cache miss → purana download path use hota hai.
6. Quota exceeded → graceful error, no fake song.
7. Auto-band cell ab bhi kaam karta hai.

## 4) Behaviour badlav (owner ko batane layak)

- **Ek-baar ka setup:** ACE model ko Kaggle dataset banakar push karna (Rishabh).
- **Har session:** koi re-download nahi, speed up, quota bachta hai.
- **Naye env vars:** `ACE_MODEL_DATASET_ID`, `ACE_MODEL_DATASET_VERSION` (secret nahi).
- **Posting band:** `POSTING_ENABLED=false`, `POSTING_NOT_BEFORE=2026-12-17` — ye draft tabhi implement hoga.

## 5) NOT VERIFIED sachha

- `datasetDataSources` ka exact Kaggle API schema docs se verify nahi hua.
- Dataset banakar end-to-end test baaki.
- Quota behaviour real world mein confirm nahi.
- Notebook fallback code abhi likha nahi gaya.
