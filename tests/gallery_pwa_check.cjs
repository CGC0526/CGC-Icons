const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const {execFileSync}=require('node:child_process');
const origin='https://example.test/docs/';
const handlers={}, maps=new Map();
const key=r=>r.url||r;
let online=true,claimed=false,skipped=false;
const requestMap=new Map([[origin,'shell']]);
async function fetchMock(r){
 if(!online)throw Error('offline');
 const u=key(r);
 const response=new Response(requestMap.get(u)||'ok');
 Object.defineProperty(response,'url',{value:u});
 return response;
}
const caches={async open(bucket){
 if(!maps.has(bucket)) maps.set(bucket,new Map());
 const m=maps.get(bucket);
 return {
  async put(r,v){m.set(key(r),v.clone());},
  async addAll(r){await Promise.all(r.map(async p=>m.set(key(p),await fetchMock(p))));},
  async match(r){return m.get(key(r))?.clone();},
  async keys(){return [...m.keys()];},
  async delete(r){return m.delete(key(r));},
 };
}};
const self={registration:{scope:origin},addEventListener:(k,v)=>handlers[k]=v,
 clients:{claim:async()=>{claimed=true;}},skipWaiting:async()=>{skipped=true;}};
const start=(k)=>new Promise((resolve,reject)=>handlers[k]({waitUntil:p=>p.then(resolve,reject)}));
function navigate(r){
 let result;
 handlers.fetch({request:r,respondWith:p=>{result=p;}});
 return result;
}
(async()=>{
 const worker='docs/gallery-sw.js';
 const code=fs.existsSync(worker)?fs.readFileSync(worker,'utf8'):execFileSync('git',['show','HEAD:'+worker],{encoding:'utf8'});
 vm.runInNewContext(code,{self,caches,fetch:fetchMock,Response,Request,URL});
 await start('install');await start('activate');assert.ok(claimed&&skipped);
 const nav={url:origin,method:'GET',mode:'navigate'};
 const img={url:origin+'previews/'+('a'.repeat(40))+'/IconSet/test.webp',method:'GET',destination:'image'};
 const fromRaw={url:'https://raw.githubusercontent.com/CGC0526/CGC-Icons/'+('a'.repeat(40))+'/IconSet/test.png',method:'GET',destination:'image'};
 requestMap.set(img.url,'image');requestMap.set(fromRaw.url,'raw image');
 assert.equal(await (await navigate(img)).text(),'image');
 assert.equal(await (await navigate(fromRaw)).text(),'raw image');
 online=false;
 assert.equal(await (await navigate(nav)).text(),'shell');
 assert.equal(await (await navigate(img)).text(),'image');
 assert.equal(await (await navigate(fromRaw)).text(),'raw image');
 assert.equal(navigate({url:origin+'catalog.json',method:'GET',destination:''}),undefined);
 assert.equal(navigate({...fromRaw,url:fromRaw.url.replace('a'.repeat(40),'main')}),undefined);
 assert.equal(navigate({...fromRaw,method:'POST'}),undefined);
 console.log('Gallery PWA worker: shell offline, scoped fixed preview cache, mutable data and non-GET requests bypassed');
})().catch(e=>{console.error(e);process.exitCode=1;});
