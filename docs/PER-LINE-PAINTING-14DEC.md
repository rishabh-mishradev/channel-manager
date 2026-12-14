# Per-line painting — jaanch aur fix (14 Dec 2026)

## Rishabh ka sawal
Video generation abhi bhi stock photos par hai kya? Har scene/line ke
liye haathon-haath high quality picture generate hokar reel banti hai?

## Sach jo mila (fix se pehle)
- Image router juda tha: `pipeline/gen_images.py` — Cloudflare FLUX →
  Zhipu CogView → Pollinations. Nightly workflow mein Cloudflare/Zhipu
  secrets wire hain (Zhipu secret banana baaki note tha).
- **Par per-line generate NAHI hota tha.** `reel_factory.py` ek reel ke
  liye EK hero painting banata tha, har line par usi ke crop/pan/grade
  variant lagte the. Wajah code mein likhi thi: Pollinations 46s/image
  throttle, quota bachana.
- Cache hero ho toh generate hi nahi hota tha (purani painting chalti).
- Is VM par Cloudflare/Zhipu key nahi hain, isliye yahan asal route
  Pollinations/cache tha. Stock Snap par nahi tha (purane one-off
  `make_*` scripts mein stock tha, system `reel_factory` mein nahi).
  RamTech = drawn motion-graphics, Editing = drawn before/after
  (format rule: painting sirf SnapBakchod).

## Fix (14 Dec)
- `reel_factory.backgrounds()`: **har line ki alag painting** router se
  generate hoti hai. Song/shayari/bakchodi ke 4-4 alag scene prompt
  (`LINE_SCENES`), ek hi style taaki reel ek duniya lage.
- Per line fallback: cached line-painting → router generate →
  cached/borrowed hero → drawn. Manifest label mein har line ka source
  gina jata hai (jhootha daava nahi).
- `gen_images.py`: OVHcloud SDXL anonymous route joda (bina key,
  1024x1536, 2/min/IP, 10 Feb 2027 retire). Pollinations 402 par
  Retry-After ruk kar ek retry (402 paisa nahi, pacing hai).
- Stock band pakka: test `test_snap_stock_band` — reel_factory mein
  pexels/pixabay/unsplash aa hi nahi sakta.

## Proof
- Test: `test_reel_factory` **27/27 pass** (3 naye per-line test samet).
- Live generate: shayari line 1 ki painting asal mein generate hui —
  route Pollinations, 576x1024, 70 KB,
  `output/perline_proof/snap-shayari-line1.jpg`. Scene prompt se mila
  (peepal, nadi kinara, shaam), neeche ka chhota logo crop ho jata hai.
- OVH endpoint live jaancha: chalta hai, shared IP par 429 aaya
  (2/min limit), isliye us pal Pollinations ne diya.

## Imaandar seema
- Bina Cloudflare/Zhipu key ke quality Pollinations 576x1024 hai —
  reel mein upscale hoti hai, "high quality" asal mein Cloudflare
  FLUX (key GitHub Secrets mein hai toh nightly mein wahi pehle
  chalega) ya Zhipu se aayegi. Zhipu secret banana baaki hai.
- Per-line generate mein samay lagega: Pollinations par 4 line ≈
  3-4 minute/reel. Cloudflare key ho toh tez.
- RamTech/Editing par painting/stock dono band rahenge (format rule);
  wahan drawn demo/before-after hi chalega jab tak asal demo recording
  nahi judti.
