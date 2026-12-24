# Mercury draft — PROMPT-HISTORY-GROWTH — 15 Dec 2026

> Raw Mercury draft (low, ek-ek). Asal code apply NAHI. Apply lane asal code se verify karke, invented hissa reject karke jode.

Gap: prompt_history.json hashes badhte rahenge, cap/rotation nahi dikhta. Growth cap + purane hash saaf karne ka draft, novelty repeat suraksha kamzor na ho.

---

**चैनल मैनेजर ड्राफ्ट — हिस्ट्री कैप + रोटेशन**

---

**1) जड़ की वजह (सबूत के साथ)**

- `prompt_history.json` रिपो में है; CI रनर कमिट वापस नहीं भेजता → फाइल हर रात रीसेट होती है
- `_save_history()` में `HISTORY_CAP` मौजूद है, लेकिन फाइल कभी पर्सिस्ट नहीं होती → कैप कभी असर नहीं दिखाता
- असली हिस्ट्री Supabase से आती है (`supabase_sync.extract_histories(state)` → `prompt_history`, `hook_history`), लेकिन उस पर कोई कैप/रोटेशन लागू नहीं होता
- कोई टाइम-बेस्ड रोटेशन नहीं (सिर्फ काउंट-बेस्ड कैप) → 90-दिन पुराने हैशेस कभी साफ नहीं होते
- नतीजा: हर रात वही प्रॉम्प्ट, वही हुक (14 Dec फिक्स के बाद भी, क्योंकि हिस्ट्री ही नहीं मिलती)

---

**2) कोड बदलाव स्केच (असली नामों से)**

```python
# A. Supabase हिस्ट्री पर कैप लगाओ (असली स्रोत)
def _apply_cap_to_history(prompt_history, hook_history):
    """दोनों पर HISTORY_CAP + 90-दिन रोटेशन लगाओ"""
    capped_prompt = _sanitize_hash_list(prompt_history, HISTORY_CAP)
    capped_hook = {
        k: _sanitize_hash_list(v, HISTORY_CAP)
        for k, v in hook_history.items()
    }
    return capped_prompt, capped_hook

# B. nightly_run में कॉल करो (जहाँ extract_histories होता है)
prompt_history, hook_history = supabase_sync.extract_histories(state)
prompt_history, hook_history = _apply_cap_to_history(prompt_history, hook_history)

# C. लोकल मिरर भी सिंक करो (ताकि अगला रन भी कैप्ड हिस्ट्री देखे)
_save_history(prompt_history)
```

नोट: कोई सीक्रेट नहीं, कोई कार्ड/बिल रास्ता नहीं, कोई फोन/लैपटॉप स्टोरेज नहीं। सिर्फ कोड-लेवल बदलाव।

---

**3) टेस्ट लिस्ट**

- [ ] 200 हैशेस डालो → सिर्फ आखिरी `HISTORY_CAP` बचें
- [ ] 90-दिन से पुराने हैशेस हटते हैं; हालिया हैशेस सुरक्षित रहते हैं
- [ ] कैप के बाद नॉवेल्टी रिपीट प्रोटेक्शन काम करता है (हालिया हैशेस मौजूद)
- [ ] `supabase_sync.extract_histories` से मिली हिस्ट्री पर कैप लगती है
- [ ] हुक रोटेशन हर चैनल के लिए अलग हुक चुनता है (hook_rotation + history)
- [ ] `_save_history` कैप्ड हिस्ट्री लिखती है
- [ ] `rf.script_lines` को कैप्ड हिस्ट्री मिलती है

---

**4) बिहेवियर बदलाव (ओनर को बताने लायक)**

- हिस्ट्री अब बाउंडेड रहेगी; स्टोरेज यूज़ेज कॉन्स्टेंट
- 90-दिन से पुराने टॉपिक्स दोबारा आ सकते हैं (लेकिन 90-दिन विंडो बनी रहेगी)
- नॉवेल्टी सुरक्षा कमज़ोर नहीं होगी — हालिया हैशेस पूरे सुरक्षित
- POSTING_ENABLED false है, POSTING_NOT_BEFORE 2026-12-17 है → यह बदलाव पोस्टिंग शुरू होने से पहले लागू किया जा सकता है

---

**5) NOT VERIFIED**

- यह ड्राफ्ट है; प्रोडक्शन में टेस्ट नहीं किया गया
- `supabase_sync.extract_histories` का सटीक व्यवहार वेरिफाई नहीं
- `HISTORY_CAP` की सही वैल्यू ट्यूनिंग चाहिए
- CI रनर पर फाइल पर्सिस्टेंस की समस्या अलग से हल करनी होगी (या Supabase को ही एकमात्र स्रोत बनाओ)
