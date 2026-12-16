const assert=require('node:assert/strict');
const {createHash,webcrypto}=require('node:crypto');
const fs=require('node:fs');
const path=require('node:path');
const {create,names,cacheKey}=require('../docs/gallery-release.js');
const root=path.join(__dirname,'..');
const repo='https://raw.githubusercontent.com/CGC0526/CGC-Icons/';
const site=new URL('https://example.chatgpt.site/');
const fixed='a'.repeat(40);
const mainApi='https://api.github.com/repos/CGC0526/CGC-Icons/git/ref/heads/main';
const text=(p)=>fs.readFileSync(path.join(root,p),'utf8');
const manifest=JSON.parse(text('docs/gallery-release.json'));
const files=Object.fromEntries(Object.entries(names).map(([k,[p]])=>[k,text(p)]));
const checksum=(x)=>createHash('sha256').update(x).digest('hex');
function oldWorkingBundle(){
 const m=structuredClone(manifest), old={...files};
 // A valid different snapshot proving no individual remote file was injected.
 const z=JSON.parse(old.snapshots);z._test=1;old.snapshots=JSON.stringify(z);
 for(const [k,s] of Object.entries(old)){
  m.files[k].size=Buffer.byteLength(s);m.files[k].sha256=checksum(s);
 }
 m.release=checksum(JSON.stringify(m.files)+'\n');m.commit='b'.repeat(40);
 return {m,old};
}
function testClient(type,storage){
 const {m,old}=oldWorkingBundle();
 const from=new Map([[mainApi,JSON.stringify({object:{sha:fixed}})],
  [repo+fixed+'/docs/gallery-release.json',JSON.stringify(manifest)],
  [site+'gallery-release.json',JSON.stringify(m)]]);
 for(const [k,[p,local]] of Object.entries(names)){
  from.set(repo+fixed+'/'+p,files[k]);
  from.set(site+local,old[k]);
 }
 if(type==='bad-remote')from.set(repo+fixed+'/docs/regional-gallery.json',files.regions+' ');
 if(type==='failed')from.clear();
 const fetch=async u=>({ok:from.has(u),text:async()=>from.get(u),headers:{get:()=>null}});
 return create({fetch,subtle:webcrypto.subtle,location:site,storage});
}
(async()=>{
 const mock=new Map();
 const store={getItem:k=>mock.get(k),setItem:(k,v)=>mock.set(k,v)};
 const online=testClient('good',store);
 let z=await online.load();assert.equal(z.mode,'remote');assert.equal(z.commit,fixed);assert.equal(z.data.snapshots._test,undefined);
 assert.ok((await online.file('flagmeta')).icons.length);
 z=await testClient('bad-remote',store).load();
 assert.equal(z.mode,'local');assert.equal(z.data.snapshots._test,1);
 z=await testClient('failed',store).load();
 assert.equal(z.mode,'previous');assert.equal(z.data.snapshots._test,1);
 const damaged=JSON.parse(mock.get(cacheKey));damaged.raw.regions+='x';mock.set(cacheKey,JSON.stringify(damaged));
 await assert.rejects(()=>testClient('failed',store).load(),/完整图册/);
 const cacheStore=new Map();
 global.caches={open:async()=>({put:async(k,v)=>cacheStore.set(k,v.clone()),match:async k=>cacheStore.get(k)?.clone()})};
 const unavailableStorage={getItem(){throw Error('blocked')},setItem(){throw Error('blocked')}};
 const fromCache=testClient('good',unavailableStorage);
 assert.equal((await fromCache.load()).commit,fixed);
 assert.equal((await testClient('failed',unavailableStorage).load()).commit,fixed);
 const [key,backup]=[...cacheStore][0];
 const parsed=JSON.parse(await backup.clone().text());
 parsed.raw.compact+='x';
 cacheStore.set(key,new Response(JSON.stringify(parsed)));
 await assert.rejects(()=>testClient('failed',unavailableStorage).load(),/完整图册/);
 delete global.caches;
 console.log('Gallery release: remote, complete fallback, last verified cache, and corrupt cache passed');
})().catch(e=>{console.error(e);process.exitCode=1;});
