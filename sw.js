/* Channel Manager service worker — cache suraksha (Tab QA):
   sirf same-origin GET, sirf r.ok, sirf basic type cache hoga.
   Cross-origin (Supabase/auth/API) aur error page kabhi cache nahi —
   warna purana/private jawab offline mein chipka reh sakta hai. */
const CACHE="mgmt-v19";
const FILES=["/","index.html","styles.css","app.js","boot.js","manifest.webmanifest","icon.svg",
 "icons/icon-192.png","icons/icon-512.png","icons/icon-maskable-512.png","icons/apple-touch-icon.png"];
self.addEventListener("install",e=>{self.skipWaiting();e.waitUntil(caches.open(CACHE).then(c=>c.addAll(FILES)).catch(()=>{}));});
self.addEventListener("activate",e=>e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
const cacheable=r=>!!r&&r.ok&&r.type==="basic";
self.addEventListener("fetch",e=>{
  if(e.request.method!=="GET")return;
  let url; try{ url=new URL(e.request.url); }catch{ return; }
  if(url.origin!==self.location.origin)return; /* Supabase/API seedha net se, cache kabhi nahi */
  if(e.request.mode==="navigate"){
    e.respondWith(fetch(e.request).then(r=>{
      if(cacheable(r)){ const cp=r.clone(); caches.open(CACHE).then(c=>c.put("index.html",cp)); }
      return r; })
      .catch(()=>caches.match("index.html")));
    return;
  }
  e.respondWith(fetch(e.request).then(r=>{
      if(cacheable(r)){ const cp=r.clone(); caches.open(CACHE).then(c=>c.put(e.request,cp)); }
      return r; })
    .catch(()=>caches.match(e.request)));
});
