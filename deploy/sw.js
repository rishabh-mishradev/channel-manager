/* Channel Manager service worker — cache suraksha (Tab QA):
   sirf same-origin GET, sirf r.ok, sirf basic type cache hoga.
   Cross-origin (Supabase/auth/API) aur error page kabhi cache nahi —
   warna purana/private jawab offline mein chipka reh sakta hai.
   Batch25 (Mercury SW-CACHE-STALE draft, asal code se verify karke):
   - install addAll fail ho toh chup nahi: log + throw, aadha cache
     lekar naya SW active nahi hoga (purana SW chalta rahega).
   - shell file (FILES) hi runtime cache hogi; baaki same-origin GET
     network se seedha, cache mein nahi — cache unbounded nahi badhegi
     aur dynamic/private jawab chipkega nahi.
   - navigate/shell fetch cache:"no-cache" (HTTP cache revalidate;
     _headers mein bhi no-cache hai). Draft ka sab-par "no-store"
     REJECT: mobile data par har icon dobara download hoga, aur
     navigate request par init-override browser mein jokhim hai —
     isliye navigate URL se fetch hota hai, credentials same-origin.
   - offline fallback cache mein na mile toh undefined ki jagah saaf
     503 jawab (respondWith(undefined) network error deta tha).
   - cache put fail (quota aadi) par warn, unhandled rejection nahi.
   - Update par auto-reload/SKIP_WAITING message NAHI (boot.js faisla:
     beech-kaam reload form uda dega); skipWaiting+clients.claim se
     naya SW agle load par khud lag jata hai. Draft ka NEW_VERSION
     postMessage REJECT: sunne wala client code hai hi nahi, dead code.
   - CACHE naam haath se badalna padta hai jab shell badle; koi
     /version.json hai hi nahi, auto-detect ka jhootha daava nahi. */
const CACHE="mgmt-v23";
const FILES=["/","index.html","styles.css","app.js","boot.js","manifest.webmanifest","icon.svg",
 "icons/icon-192.png","icons/icon-512.png","icons/icon-maskable-512.png","icons/apple-touch-icon.png"];
const BASE=(self.registration&&self.registration.scope)||self.location.href||(self.location.origin+"/");
const SHELL=new Set(FILES.map(f=>{ try{ return new URL(f,BASE).pathname; }catch{ return "/"+f; } }));
self.addEventListener("install",e=>{self.skipWaiting();e.waitUntil(
  caches.open(CACHE).then(c=>c.addAll(FILES))
    .catch(err=>{ console.error("[SW] precache fail, naya SW nahi lagega:",err); throw err; }));});
self.addEventListener("activate",e=>e.waitUntil(
  caches.keys()
    .then(ks=>Promise.all(ks.filter(k=>k!==CACHE).map(k=>caches.delete(k))))
    .catch(err=>console.warn("[SW] purani cache saaf nahi hui:",err))
    .then(()=>self.clients.claim())));
const cacheable=r=>!!r&&r.ok&&r.type==="basic";
const putCache=(key,r)=>{ const cp=r.clone();
  caches.open(CACHE).then(c=>c.put(key,cp))
    .catch(err=>console.warn("[SW] cache put fail:",err)); };
const offline503=()=>new Response("Offline: app load nahi ho paya, net jod kar dobara kholo.",{
  status:503,headers:{"Content-Type":"text/plain; charset=utf-8","Cache-Control":"no-store"}});
self.addEventListener("fetch",e=>{
  if(e.request.method!=="GET")return;
  let url; try{ url=new URL(e.request.url); }catch{ return; }
  if(url.origin!==self.location.origin)return; /* Supabase/API seedha net se, cache kabhi nahi */
  if(e.request.mode==="navigate"){
    e.respondWith(fetch(e.request.url,{cache:"no-cache",credentials:"same-origin"}).then(r=>{
      if(cacheable(r))putCache("index.html",r);
      return r; })
      .catch(async()=>await caches.match("index.html")||await caches.match("/")||offline503()));
    return;
  }
  if(!SHELL.has(url.pathname))return; /* shell ke bahar: browser ka apna raasta, SW cache nahi */
  e.respondWith(fetch(e.request,{cache:"no-cache"}).then(r=>{
      if(cacheable(r))putCache(e.request,r);
      return r; })
    .catch(async()=>await caches.match(e.request)||offline503()));
});
