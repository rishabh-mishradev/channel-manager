# Mercury draft — app.js secretGuard S5 fixes (15 Dec 2026)

Gap: app.js review ka S5 point untouched tha (S1/S2 ho chuka, S3 SW/PWA drafts mein, S4 CAS mein). Asal code `app.js:2028` (deploy/app.js identical), callers botAnswer + chat submit mask, purane test mercury-bughunt B4.

## Asal code par verify hue gap (probe)
- False positive: "token hai mere paas metro ka", "password hai to login kar lo" rukte the.
- False negative (slip): hf_/nvapi-/xai-/pplx- key shapes, Bearer/Authorization, OTP/CVV/UPI PIN, card number, "password\nvalue" (value agli line), split "sk - long", Telegram bot token, "mera pin 4829 hai".

## Mercury rounds
- Round 1: length par kata, khaali (12,970 token).
- Round 2 (15,753 token): draft aaya par probe 33/49 — root bug `(?=\S*[\d\W])` mein space khud \W hai, isliye har agla shabd value-like laga aur aam baat ruk gayi; MSG placeholder tha; pin/Telegram gayab.
- Corrected round 2 baar length-khaali (16,244 + 23,525 token).
- Round 4 (9,276 token): reject — exact-sentence allowlist (cheating, nayi aam baat phir rukegi), bina-length shapes (sk- akela block), `\s+` collapse se newline rule dead, card bina separator 16-digit number bhi block.
- Final neeche Muse splice hai Mercury ke dhaanche par. Kul Mercury ~77,768 token.

## Final draft (apply par app.js + deploy/app.js dono, identical)
```javascript
function secretGuard(raw){
 if(typeof raw!=="string") return null;
 const s=raw;
 const stop=new Set(["to","mere","meri","mera","paas","kal","aaj","ka","ki","ke","hai","nahi","galat","kaise","kya","bhool","badal","badalna","badlun","change","reset","kaam","matlab","recipe","plan","number","metro","login","kar","karo","batao","rakhu","kahan","wala","wali","bhi","aur","se","par","mein","tha","thi","gaya","aaya","dala"]);
 const shapes=/(sk-[A-Za-z0-9_\-]{20,}|gsk_[A-Za-z0-9]{20,}|AIza[A-Za-z0-9_\-]{20,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[baprs]-[A-Za-z0-9\-]{10,}|AKIA[A-Z0-9]{16}|hf_[A-Za-z0-9]{20,}|nvapi-[A-Za-z0-9_\-]{20,}|xai-[A-Za-z0-9]{20,}|pplx-[A-Za-z0-9]{20,}|eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|\b\d{8,}:[A-Za-z0-9_-]{30,}\b|\bbearer\s+[A-Za-z0-9_\-\.]{10,}|\b(?:\d{4}[ -]){3}\d{4}\b|\bsk\s*-\s*[A-Za-z0-9_\-]{20,})/i;
 let hit=shapes.test(s);
 if(!hit){
  const kw="(?:api[ _-]?key|secret|token|password|passwd)";
  let m;
  if(new RegExp("\\b"+kw+"\\s*[:=]\\s*\\S+","i").test(s)) hit=true;
  else if((m=s.match(new RegExp("\\b"+kw+"\\s+(?:hai|is)\\s+(\\S+)","i")))&&!stop.has(m[1].toLowerCase().replace(/[^a-z]/g,""))) hit=true;
  else if((m=s.match(new RegExp("\\b"+kw+"\\s*\\n\\s*(\\S+)","i")))&&!stop.has(m[1].toLowerCase().replace(/[^a-z]/g,""))) hit=true;
  else if((m=s.match(/\b(?:mera|meri|my)\s+(?:password|token|secret)\s+(\S+)/i))&&!stop.has(m[1].toLowerCase().replace(/[^a-z]/g,""))) hit=true;
  else if(/\b(?:otp|cvv|pin)\b\s*(?:hai|is|:|=|-)?\s*\d{3,6}\b/i.test(s)) hit=true;
  else if(/\b\d{4,6}\s+(?:otp|cvv|pin)\b/i.test(s)) hit=true;
 }
 if(!hit) return null;
 return `RUKO — ye key/password jaisa lag raha hai. Maine ise na queue mein lagaya, na AI ko bheja, na yahan dohra raha hoon.\n\nKey chat ya app mein kabhi mat daalo — woh GitHub Secrets/backend mein rehti hai. Agar ye asal key hai toh use provider par jaakar delete/revoke karke nayi banao, kyunki chat mein aa gayi hai.`;
}
```
Vyavhaar: explicit `keyword: value`/`keyword=value` hamesha block; `keyword hai/is value` aur `mera password value` mein Hindi stopword (to/mere/paas/kal/kaise...) allow, baaki value block; OTP/CVV/PIN sirf digit-context mein; card sirf 4-4-4-4 grouped; phone/views/date allow.

## Test (offline, asal run)
- Probe **62/62 PASS** (allow 27, block 35; non-string/empty safe), message mein secret echo nahi (echo-check OK).
- Asal app.js ki /tmp copy par splice: `node --check` SYNTAX_OK, secretGuard ek hi definition.
- Asal pipeline apply NAHI kiya (Phase 4 apply batch chal raha hai).

## Apply-ready
Haan draft ke roop mein — shart: Phase 4 batch ke baad asal app.js dobara padh kar splice, deploy/app.js dohrana, JS suite (khaas mercury-bughunt B4) + browser Chotu jaanch. Seema: stopword list Hindi/Hinglish par hai, nayi aam baat false-positive ho sakti hai — block message surakshit disha mein hai (queue/AI mein nahi jaata), par owner ko apply par batana hai. Split-secret har roop (s k - ...) jaan-boojh kar nahi pakda — app chat kahin bhejta nahi, zyada sakhti aam baat rokegi.

Agla gap: SEV+MED/LOW+novelty-UI+ye draft ka apply lane (Phase 4 batch ke baad), ya agla untouched gap. Kuch post/deploy/push/network/secrets nahi, posting taale band.
