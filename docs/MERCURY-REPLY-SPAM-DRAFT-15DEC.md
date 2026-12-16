# Mercury reply spam/draft hardening draft — 15 Dec 2026

Asal pipeline apply NAHI kiya (batch15 chal raha hai). Posting taale band.

## Gap (asal code se verify)
app.js `isSpamComment` sirf http/www./telegram/whatsapp par aao/free follower pakadta tha. Probe se nikalte the: `hxxp://`, `t.me/`, `wa.me/`, zero-width joda free-follower, `f r e e` spaced, phone number, crypto double paisa. `draftFor` channel nahi dekhta tha — snap comment par bhi rate/50% advance vaada-draft ban jaata tha.

## Mercury rounds (low, ek-ek call)
- Round1 16,637 token: dhaancha sahi par chook — `_spamNormalize` digits ko leet akshar bana deta tha, phone regex kabhi match nahi (apna test phone par fail), akele crypto/profit/investment spam (jhootha alarm), test mein 'rate' chhota akshar fail.
- Corrected round 28,218 token REJECT: scope ghata (templates/draftFor gayab), zero-width akela spam, koi bhi spaced text spam, snap baat galat samjhi.

## Final splice (Muse, Mercury dhaanche par)
Neeche ka code `REPLY_TEMPLATES`/`_kwHit`/`isSpamComment`/`draftFor` ka replacement hai. Phone jaanch asal digits par alag, squash sirf akshar par, akele crypto/profit spam nahi, `draftFor(text, channel)` snap par price/booking skip.

Caller patch (apply samay): `draftFor(f.get("text"), f.get("channel"))`, `draftFor(r.text, r.channel)` autoDraft mein; app.js + deploy/app.js dono ek jaisa.

## Test
Offline probe 35/35 PASS (15 spam, 12 jhootha-alarm-nahi, 8 draft). Browser jaanch NOT VERIFIED.

## Apply-ready
Haan draft ke roop mein, shart batch15 ke baad asal app.js dobara padh kar splice + deploy dohrana + JS suite. Seema: phone number wala asal graahak comment bhi spam rukega — jaan-boojh kar, number public comment mein surakshit nahi; owner haath se queue mein daal sakta hai nahi (form bhi rokega), apply par owner ko batana hai.
const REPLY_TEMPLATES = [
 {k:["price","rate","kitna","charge","cost","daam"], d:"Dhanyavaad bhai! Rate kaam ke hisaab se hota hai — aap apni zaroorat bata do, main sahi daam aur samay dono saaf bata dunga. 50% advance par kaam shuru hota hai.", skipOnSnap:true},
 {k:["book","booking","shaadi","wedding","date"], d:"Bahut badhai ho! Date aur jagah bata do, main availability jaanch kar turant bata deta hoon. Booking 50% advance se pakki hoti hai.", skipOnSnap:true},
 {k:["bakwaas","bekar","faltu","hate","ghatiya"], d:"Bhai, baat sun li. Kya khaas pasand nahi aaya woh bata do, agli video mein sudhaar pakka milega. "},
 {k:["collab","saath","promote","shoutout"], d:"Dhanyavaad! Collab ke liye apna page/channel aur idea bhej do, dekh kar jawab deta hoon."},
 {k:["mast","badhiya","super","wah","kya baat","nice","good","awesome","❤","👍"], d:"Dil se dhanyavaad bhai! Aisi hi reel roz aayegi, page ko follow kar lo taaki miss na ho."},
];
function _kwHit(t,k){
 const escRe=k.replace(/[.*+?^${}()|[\]\\]/g,"\\$&");
 return new RegExp("(?<![\\p{L}\\p{N}])"+escRe+"(?![\\p{L}\\p{N}])","u").test(t);
}
function _spamSquash(text){
 return String(text||"").toLowerCase()
  .replace(/[​-‍﻿­]/g,"")
  .replace(/0/g,"o").replace(/1/g,"i").replace(/3/g,"e").replace(/4/g,"a").replace(/5/g,"s").replace(/7/g,"t")
  .replace(/[^a-z]/g,"");
}
function isSpamComment(text){
 const raw=String(text||"");
 const digits=raw.replace(/[^\d]/g,"");
 if(/(?:\+?91[\s-]?)?[6-9](?:[\s-]?\d){9}\b/.test(raw)) return true;
 const t=raw.toLowerCase().replace(/[​-‍﻿­]/g,"");
 if(/(?:https?:\/\/|hxxps?:\/\/|www\.|t\.me\/|wa\.me\/|bit\.ly\/|tinyurl\.com)/.test(t)) return true;
 const sq=_spamSquash(raw);
 const phrases=["freefollower","freesubscriber","freelike","buyfollower","getfollower","increasefollower","telegramparaao","telegrampeaao","whatsappparaao","whatsapppeaao","doublepaisa","guaranteedreturn","earnmoneyfast","passiveincome"];
 return phrases.some(p=>sq.includes(p));
}
function draftFor(text,channel){
 if(isSpamComment(text)) return "";
 const t=String(text||"").toLowerCase();
 for(const tpl of REPLY_TEMPLATES){
  if(channel==="snap"&&tpl.skipOnSnap) continue;
  if(tpl.k.some(k=>_kwHit(t,k))) return tpl.d;
 }
 return "Dhanyavaad bhai comment ke liye! Baat note kar li hai, agli reel mein jawab milega.";
}
