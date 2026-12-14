# Per-line photo — painting band (14 Dec 2026)

Rishabh: "Bhai painting kyu bhai photos cahiye."
- SnapBakchod shayari/gaana/bakchodi: har line ki alag
  photo-realistic Indian scene photo generate hogi, painting style BAN.
- Prompt style (reel_factory.PHOTO_STYLE + gen_images.PHOTO_STYLE):
  photorealistic DSLR photo, 85mm, natural skin, real Indian location,
  not a painting/illustration/anime/cartoon/CGI. Fantasy scene
  (glowing heart, paper birds, dream bubble) asal scene se badle.
- Cache naam photo-line/photo-hero — purani painting cache dobara
  kabhi nahi chalegi, borrow bhi sirf photo-hero.
- Format niyam: snap allowed photo_realistic, painting+stock BAN
  (channel_formats, brand_bible, dynamic_prompt_engine sab update).
- Proof: output/perline_proof/snap-shayari-line1-photo.jpg
  (Pollinations, 576x1024). Yahan Cloudflare/Zhipu key nahi, isliye
  chehre naram/AI-look hai; asal tez quality Cloudflare FLUX se
  nightly run mein aayegi (key GitHub Secrets mein).
- Test: test_reel_factory + test_audit_automation 32/32 pass.

## Pakka sudhaar (14 Dec, Rishabh ke shabd)
"Bhai mughe painting jaisi bilkul nahi cahiye asal ladka ladki ki
images cahiye matlab real images... har photo real life cahe wo janwar
ho ped paudhe ya aadmi aurat ya koi car ya bus kuch bhi ho ek dum
real images cahiye or wahi generate hongi."
- Ek hi central niyam: `pipeline/real_photo_rules.py` — gen_images,
  reel_factory, channel_formats sab yahi padhte hain.
- Prompt: exact subject ki real-life photorealistic DSLR photo; skin/
  baal, fur/pankh, patte/chhaal, metal/glass/sadak — jo subject ka
  asal texture hai wahi. Scene mein log na hon toh log ghusenge nahi
  (pehle har prompt mein Indian people pakka tha — janwar/car wale
  scene mein bhi log aa sakte the, woh kami theek).
- `gen_images.generate()` khud style lagata hai; painting/anime/
  cartoon/illustration/CGI/digital-art maangne wala prompt route tak
  pahunche bina REJECT.
- `check_format` ab "Painting Style"/"anime_visual"/"cartoon-photo"
  jaise roop bhi pakadta hai, teeno channel par.
- Quality gate: Snap background drawn-fallback/painting/anime/cartoon/
  stock source se aaya ho toh preview-ready NAHI (render bg_source
  gate ko deta hai). RamTech/Editing ke labelled mockup photo ka
  daava nahi karte, woh alag hain.
- deploy/app.js mein purana "Painting/AI visual chalega" bacha tha —
  hata diya, app.js jaisa real-life niyam wahan bhi.
- Test: naya `test_real_photo_rules.py` (7 test) + reel_factory +
  audit = 39/39 pass, JS syntax OK.
- Imaandar seema: gate prompt/source/format pakadta hai; generate hui
  tasveer asal mein painting-jaisi nikli ya nahi, ye pixel se pakka
  nahi naapa ja sakta — woh Rishabh ki aankh / vision jaanch se hi
  pakka hoga. Quality route (Cloudflare) par bhi nirbhar hai.
