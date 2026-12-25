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
   25 Dec v10 safai: v9 frontend mein jo element hai hi nahi, unke mare
   reference jad se hataye. Sirf wahi bacha jo asal
   mein chalta hai — theme, install prompt pakadna, SW register. */
window.__installPrompt=null;
window.addEventListener('beforeinstallprompt',function(e){e.preventDefault();window.__installPrompt=e;});
window.addEventListener('appinstalled',function(){window.__installPrompt=null;});
/* Relative path: app subdirectory mein host ho toh bhi sahi sw.js mile.
   Update par auto-reload NAHI — sw.js khud skipWaiting+clients.claim karta
   hai, SKIP_WAITING handler hai hi nahi, aur beech-kaam reload form uda dega. */
if('serviceWorker' in navigator){navigator.serviceWorker.register('sw.js').catch(function(){});}
