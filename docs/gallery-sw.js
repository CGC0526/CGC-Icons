/* The release loader validates and saves one complete catalog; this worker caches
   only the application shell and immutable public image previews. */
'use strict';
const PREFIX='cgc-gallery-v1:';
const SHELL=PREFIX+'shell', PREVIEWS=PREFIX+'previews';
const scope=new URL(self.registration.scope);
const shell=['./','./gallery-release.js','./gallery.webmanifest','./gallery-icon-192.png','./gallery-icon-512.png'];
const shellURLs=new Set(shell.slice(1).map(p=>new URL(p,scope).href));
const home=scope.href;
const previewLimit=240;
let writes=Promise.resolve();
self.addEventListener('install',e=>e.waitUntil((async()=>{
 const c=await caches.open(SHELL);
 await c.addAll(shell.map(url=>new Request(new URL(url,scope),{cache:'reload'})));
 await self.skipWaiting();
})()));
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
function isPreview(r,u){
 if(r.destination!=='image'||u.search||u.hash)return false;
 if(u.origin===scope.origin&&u.href.startsWith(scope.href)){
  return /^previews\/[0-9a-f]{40}\/IconSet\/.+\.webp$/i.test(u.href.slice(scope.href.length));
 }
 return u.origin==='https://raw.githubusercontent.com'&&
 /^\/CGC0526\/CGC-Icons\/[0-9a-f]{40}\/IconSet\/.+\.png$/i.test(u.pathname);
}
self.addEventListener('fetch',e=>{
 const r=e.request,u=new URL(r.url);
 if(r.method!=='GET')return;
 if((r.mode==='navigate'&&u.origin===scope.origin&&(u.pathname===scope.pathname||u.pathname===scope.pathname+'index.html'))||shellURLs.has(u.href)){
  const key=r.mode==='navigate'?home:u.href;
  e.respondWith((async()=>{
   const c=await caches.open(SHELL);
   try{
    const net=await fetch(r);
    if(!net.ok||new URL(net.url).origin!==scope.origin)throw Error('Shell unavailable');
    await c.put(key,net.clone()).catch(()=>{});
    return net;
   }catch{return await c.match(key)||Response.error();}
  })());
  return;
 }
 if(!isPreview(r,u))return;
 e.respondWith((async()=>{
  try{
   const c=await caches.open(PREVIEWS);
   const hit=await c.match(r);
   if(hit)return hit;
   const net=await fetch(r);
   if(net.ok){
    const copy=net.clone();
    // Serialise writes and eviction under concurrent lazy image requests.
    writes=writes.catch(()=>{}).then(async()=>{
     await c.put(r,copy);
     const keys=await c.keys();
     await Promise.all(keys.slice(0,Math.max(0,keys.length-previewLimit)).map(k=>c.delete(k)));
    });
    await writes.catch(()=>{});
   }
   return net;
  }catch{return Response.error();}
 })());
});
