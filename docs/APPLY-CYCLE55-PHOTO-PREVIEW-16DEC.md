# Apply Cycle55 — Approval photo img preview (16 Dec 2026 ~04:07 IST)

Mercury Cycle55 Gap1 asal jagah mediaPlayerHTML thi (line ~871 wala
video song package ka hai, photo ka nahi). photo_post jpg media_url
generic mein aata tha aur sirf "Media kholo" link dikhta tha.

Badlav (app.js + deploy/app.js, mirror identical): generic image
(jpg/png/webp/gif, query/hash ke saath bhi) par <img> preview +
"Photo kholo / download" link + SHA line. Video/audio/unknown/
khaali haal pehle jaise.

Test: tests/cycle55-photo-preview.test.js 6/6 pass; Cycle54
regression 16/16 pass; node --check pass.

NOT VERIFIED: live app button -> backend photo_post run -> Approval
asal photo + approve. Push/deploy/post nahi; posting 17 Dec +
Rishabh final OK tak band.
