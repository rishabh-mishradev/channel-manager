/* boot.js — head mein load, strict-CSP safe bootstrap (inline script ki jagah) */
window.__installPrompt=null;
window.addEventListener('beforeinstallprompt',function(e){e.preventDefault();window.__installPrompt=e;var b=document.getElementById('installBtn');if(b)b.hidden=false;});
if('serviceWorker' in navigator){navigator.serviceWorker.register('/sw.js').catch(function(){});}
document.addEventListener('DOMContentLoaded',function(){
 document.addEventListener('click',function(e){
  var s=document.getElementById('moreSheet'); if(!s)return;
  if(e.target.closest&&e.target.closest('#moreBtn')){s.hidden=!s.hidden;return;}
  if(e.target.closest&&e.target.closest('#moreClose')){s.hidden=true;return;}
  if(e.target===s){s.hidden=true;return;}
  if(e.target.closest&&e.target.closest('.more-grid [data-tab]')){s.hidden=true;}
 });
});
