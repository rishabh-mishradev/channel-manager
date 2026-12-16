# Apply Cycle54 — app-side photo_post queue (16 Dec 2026 ~03:55–03:58 IST)

Mercury Cycle54 draft (docs/MERCURY-CYCLE54-APP-PHOTO-POST-QUEUE-16DEC.md)
Muse ne sudhaaron ke saath asal code mein lagaya. Draft ki 4 kami sudhari:
VALID_KINDS/TOAST_MAP constants nahi the (inline whitelist/toast map par
lagaya), throw ki jagah toast + return null, whitespace-only caption/title
roka, caption/title >500 app-side roka (backend seema), reel_kind
photo_post par "" pakka. Extra: job.script photo_post par "" (script
caption/prompt kabhi na bane), topic post.topic||post.title.

Badlav (app.js + deploy/app.js, dono ek jaise):
- queueGeneration whitelist mein "photo_post" — pehle maangne par chup-chaap
  reel ban jata tha.
- image_prompt: photo_post par post.image_prompt -> post.topic -> post.title
  (script kabhi nahi); baaki kind purane.
- Toast map mein photo_post: "Photo Post".
- Pipeline card par "Photo Post banao" button + generateForPost handler
  whitelist mein photo_post (pehle button/handler dono nahi the).

Test: tests/cycle54-photo-post-queue.test.js 16/16 pass; Cycle52
regression 5/5 pass; node --check pass; app/deploy mirror identical.

NOT VERIFIED: live app mein button dabakar asal job -> backend photo_post
run -> Approval mein asal photo. Push/deploy/post nahi hua; posting
17 Dec + Rishabh final OK tak band.
