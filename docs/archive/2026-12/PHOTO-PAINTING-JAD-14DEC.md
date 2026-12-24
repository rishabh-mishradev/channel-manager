# Photo painting-jaisi kyun aa rahi thi — jad aur fix (14 Dec 2026)

Rishabh naraz: "paintings kyu aa rahi hai, natural normal photos kyu
generate nahi ho rahi". Jaanch mein 3 jad mili, teeno code mein theek ki.

## Jad 1 — Prompt mein banned shabd hi painting bula rahe the
Style suffix mein likha tha "not a painting, not anime, not cartoon,
not CGI, not digital art...". Flux negative prompt samajhta NAHI hai —
model ko "painting/anime/cartoon" shabd milte the, wohi style kheench
leta tha. Fix: `real_photo_rules.py` ka style ab sirf POSITIVE hai —
"ordinary candid snapshot shot on a smartphone in natural daylight,
unposed, ordinary real people, imperfect everyday faces". Prompt mein
banned style ka ek shabd bhi nahi jata (test se pakka).

## Jad 2 — Scene hi painting wala tha
Shayari scene: "lovers parting at dusk, diyas, peepal, golden hour,
haveli, poet, brass lamp" — ye sab model ke liye painting ka signal
hai. Fix: `reel_factory.py` ke saare scene normal din, aam jagah, aam
kapde — concrete steps, plastic chair, rooftop water tank, hostel desk.

## Jad 3 — Route hi soft/painting deta tha, aur gate use pass kar deta tha
Local par Cloudflare/Zhipu key nahi hain (GitHub Secrets mein hain),
isliye asal mein Pollinations anonymous chal raha tha. 14 Dec asal test:
naye daylight prompt par bhi Pollinations Flux soft, anime-jaisa chehra
aur kharab haath deta hai; gptimage 402, seedream/nanobanana 403,
OVH SDXL 429. Ye route normal photo de hi nahi sakta.
Upar se quality gate cache wali photo ko bina route jaane pass kar deta
tha — purani painting cache "preview-ready" ho gayi thi.

## Fix jo laga
1. Cloudflare route ab **FLUX.2 klein-4b** (multipart, asal 768x1344
   portrait) pehle, fail par flux-1-schnell steps=8. Zhipu dusra.
   Sirf ye 2 route "photo-quality" hain.
2. Pollinations `model=flux` pakka + 768x1344, par DRAFT hi rahega.
   OVH sabse aakhiri draft.
3. Har generated photo ke saath `.route` sidecar — cache se uthne par
   bhi gate ko route pata rahega.
4. **Quality gate:** Snap reel ki photo pollinations/ovh/route-unknown/
   hero/borrowed/drawn se aayi ho toh preview-ready NAHI milega.
   Sirf cloudflare/zhipu wali photo pass hogi.
5. Test: 35/35 pass (naya DraftRouteGate test samet). Purani
   shayari_v2 cache par gate ab FAIL deta hai — saboot chalakar dekha.

## Proof tasveerein (output/photo_proof_14dec/)
- Pehle wali painting-jaisi: output/perline_proof/snap-shayari-line1-photo.jpg
- Naye prompt par Pollinations: pollinations-flux.jpg — din ki roshni,
  asal jagah, pehle se behtar, par chehra ab bhi soft/AI-jaisa.
  Isiliye ye route draft rakha hai, ready nahi mana jayega.

## Imaandar seema
Asal normal photo ka proof yahan nahi ban sakta — Cloudflare/Zhipu key
sirf GitHub Secrets mein hai. Laptop push ke baad nightly run mein
FLUX.2 se photo banegi, tabhi asal proof milega. Tab tak koi bhi
painting-jaisi reel "ready" nahi kahlayegi — gate rok dega.
