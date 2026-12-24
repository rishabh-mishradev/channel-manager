/* Theme (25 Dec v2): paint se pehle tay — jhalak nahi.
   User ki pasand (mgmtTheme) sabse upar; warna system dark,
   warna raat 19-06 dark. Galti par light hi rahega. */
try{
 var _th=null; try{ _th=localStorage.getItem('mgmtTheme'); }catch(e){}
 if(_th!=='dark'&&_th!=='light'){
  var _sysDark=false; try{ _sysDark=!!(window.matchMedia&&matchMedia('(prefers-color-scheme: dark)').matches); }catch(e){}
  var _hr=new Date().getHours();
  _th=(_sysDark||_hr>=19||_hr<6)?'dark':'light';
 }
 document.documentElement.setAttribute('data-theme',_th);
}catch(e){}
/* boot.js — head mein load, strict-CSP safe bootstrap (inline script ki jagah).
   beforeinstallprompt jaldi pakadne ke liye defer NAHI (Batch24 jaanch):
   chhoti file hai, aur app.js installBtn ka asal malik hai — button hamesha
   dikhta hai taaki prompt na aaye toh manual "Install app" raasta mile. */
window.__installPrompt=null;
window.addEventListener('beforeinstallprompt',function(e){e.preventDefault();window.__installPrompt=e;var b=document.getElementById('installBtn');if(b)b.hidden=false;});
/* app.js bhi yahi karta hai; boot mein dohraav sirf isliye ki app.js load
   fail ho jaye toh bhi install ke baad button chipka na rahe. */
window.addEventListener('appinstalled',function(){window.__installPrompt=null;var b=document.getElementById('installBtn');if(b)b.hidden=true;});
/* Relative path: app subdirectory mein host ho toh bhi sahi sw.js mile.
   Update par auto-reload NAHI — sw.js khud skipWaiting+clients.claim karta
   hai, SKIP_WAITING handler hai hi nahi, aur beech-kaam reload form uda dega. */
if('serviceWorker' in navigator){navigator.serviceWorker.register('sw.js').catch(function(){});}

/* Purane/SVG node par closest na ho toh bhi parent chain se dhoondho. */
function closestEl(el,selector){
 while(el&&el.nodeType===1){
  if(el.matches&&el.matches(selector))return el;
  el=el.parentNode;
 }
 return null;
}
function focusEl(el){
 if(!el||!el.focus)return;
 try{el.focus({preventScroll:true});}catch(_){el.focus();}
}
function setMoreSheet(open,returnFocus){
 var s=document.getElementById('moreSheet');
 var btn=document.getElementById('moreBtn');
 if(!s)return;
 s.hidden=!open;
 if(btn)btn.setAttribute('aria-expanded',open?'true':'false');
 if(open)focusEl(document.getElementById('moreClose'));
 else if(returnFocus)focusEl(btn);
}
document.addEventListener('DOMContentLoaded',function(){
 var s=document.getElementById('moreSheet');
 var btn=document.getElementById('moreBtn');
 if(s&&btn)btn.setAttribute('aria-expanded',s.hidden?'false':'true');
 document.addEventListener('click',function(e){
  var sheet=document.getElementById('moreSheet'); if(!sheet)return;
  if(closestEl(e.target,'#moreBtn')){setMoreSheet(sheet.hidden,true);return;}
  if(closestEl(e.target,'#moreClose')){setMoreSheet(false,true);return;}
  if(e.target===sheet){setMoreSheet(false,true);return;}
  /* Grid se tab chuna — focus More par wapas NAHI, naya tab hi aage hai. */
  if(closestEl(e.target,'.more-grid [data-tab]')){setMoreSheet(false,false);}
 });
 document.addEventListener('keydown',function(e){
  if(e.key!=='Escape')return;
  var sheet=document.getElementById('moreSheet');
  if(sheet&&!sheet.hidden)setMoreSheet(false,true);
 });
});
