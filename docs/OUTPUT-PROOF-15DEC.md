# Output Proof — 15 Dec 2026 raat (asal render jaanch)

## Kya chalaya
- Asal gaana: `output/kaggle_ace/take1-roman-hi.mp3` (60s, Kaggle ACE take1)
- Lyrics: Abhi shok ke liye likhta hu / Kabhi jarurat ban jayegi / Aaj lafzon mein bayaan karta hoon / Kal yehi mohabbat ban jayegi
- 4 per-line photo Pollinations draft route se (VM mein Cloudflare/Zhipu key nahi hai — woh GitHub Secrets mein hai)
- `song_video.render_song_outputs()` asal code se

## Asal bug mila aur sudhaara
Relative `out_dir` par render toot jata tha: ffmpeg `cwd=tmp` ke saath segment PNG path nahi milta tha. Tests absolute path use karte the isliye pakda nahi gaya.
Fix `pipeline/song_video.py`: `out_dir` aur `audio_path` hamesha `os.path.abspath`.
`test_song_video.py` PASS.

## Output (jaanch render, post ke liye NAHI)
- Teaser: 1080x1920, H.264+AAC, 24fps, 29.71s, 9,940,612 bytes, probe ok
- Long: 1920x1080, H.264+AAC, 24fps, 59.13s, 22,752,163 bytes, probe ok
- Frame jaanch (5s, 20s): photo asal jaisi cinematic, chehra nahi kata, text ek line word-by-word, pill safe zone mein, dissolve transition
- Photo quality: Pollinations photo asal jaisi bani par watermark hai — draft route sahi band hai

## Quality gate sachha band raha
Status `preview-blocked-quality`, wajah:
1. Background draft route (Cloudflare/Zhipu asal photo chahiye)
2. Awaaz ka saboot nahi (vocal_verified nahi)
3. Lyric alignment verified nahi (timing estimated)

## Chotu
- `chotu_brain.evidence_pack` + `answer_queue` offline chalaya, jawab bana
- Live LLM jawab NOT VERIFIED: VM mein Groq/Gemini/NVIDIA key nahi, Worker deploy + CHOTU_OWNER_EMAIL secret + Backend URL owner kadam baaki

## Baaki asal output ke liye
1. GitHub Actions nightly/manual run jahan Cloudflare photo key hai — wahi asal photo banegi
2. Vocal + alignment jaanch (Whisper/Groq) usi run mein
3. Supabase schema live (owner SQL kadam) taaki Approval mein video aaye
4. Chotu Worker deploy + secret + Backend URL
5. Posting band: 17 Dec final OK
