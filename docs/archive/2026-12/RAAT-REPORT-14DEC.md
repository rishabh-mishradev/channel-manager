# Raat report — 14 Dec 2026 (jo nahi hua woh sab)
Kuch post nahi hua. 16 Dec taala + final OK pakka. Netlify credit nahi.

## Subah ki 5 reel (system se, output/reel_queue_14dec_v2/)
- snap-song 12.1s preview-ready — Rishabh ke lyrics exact, word-by-word
- snap-shayari 15.6s preview-ready — Rishabh ki shayari exact
- snap-bakchodi 14.2s — quality gate par atki (background detail kam), sudhaar chal raha hai
- framewala-editing 11.3s preview-ready — before/after
- ramtech-reel 11.7s preview-ready — motion-graphics, painting nahi
Sab 1080x1920, audio ke saath. Song preview music-bed par hai, gaya gaana nahi — jhootha daava nahi.

## ACE asal gaana — teen raaste taiyaar, gaana abhi bana nahi
Token GitHub Secret mein hai, yahan nahi; anonymous quota fail ho chuka.
1. GitHub Actions ace-song Run (push ke baad) — HF_TOKEN secret se
2. Kaggle notebook pipeline/ace_kaggle/ (ace_kaggle.ipynb + script, test 7/7)
3. ace_spaces.py — doosre Space raaste
Ek Run par pehla asal gaya gaana banega.

## Per-line photo generate
Code har line alag photo-realistic photo mangta hai (painting style hataya,
"not a painting" prompt mein). Asal rukawat: Cloudflare/Zhipu key yahan
nahi (GitHub Secret mein), Pollinations anonymous 402/500 de raha hai.
gen_images fix: error-page reject, dead-route circuit-breaker, atomic save.
ZHIPU_API_KEY secret banana baaki (channel-manager naam ki alag free key,
Madhav wali reuse nahi). Nightly mein render step jodna Rishabh ke OK par.

## Checklist baaki point poore
- YT upload media-bytes: posting.py resumable upload poora, do taale pakke,
  dry-run network nahi, stub test pass
- Telegram chat id tool: pipeline/telegram_chat_id.py, token print kabhi nahi;
  id nikal kar GitHub Secret TELEGRAM_CHAT_ID mein dalna baaki
- Pixabay fallback pakka (key rate-limit par atki, kal try)
- Profile drafts taiyaar, lagana OK par

## Rishabh ke kadam (subah)
1. Laptop git push
2. GitHub Actions ace-song Run (lyrics khaali = uska gaana)
3. ZHIPU_API_KEY secret, TELEGRAM_CHAT_ID secret
4. 16 Dec ke baad final OK tabhi posting chalu
