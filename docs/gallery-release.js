/* Only complete, checksum-matched catalog sets become visible. */
(function(root){
 'use strict';
 const names={compact:['docs/catalog.json','catalog.json'],regions:['docs/regional-gallery.json','regional-gallery.json'],stable:['docs/stable-index.json','stable-index.json'],discovery:['docs/discovery.json','discovery.json'],snapshots:['docs/catalog-snapshots.json','catalog-snapshots.json'],meta:['docs/rights/app-sources.json','rights/app-sources.json'],flagmeta:['docs/rights/flag-sources.json','rights/flag-sources.json']};
 const core=['compact','regions','stable','discovery','snapshots'];
 const repo='https://raw.githubusercontent.com/CGC0526/CGC-Icons/';
 const api='https://api.github.com/repos/CGC0526/CGC-Icons/git/ref/heads/main';
 const sha1=/^[0-9a-f]{40}$/;
 const sha256=/^[0-9a-f]{64}$/;
 const manifestName='gallery-release.json';
 const cacheKey='cgc.gallery.last-good.v1';
 const enc=new TextEncoder();
 const maxCore=2_500_000;
 const MAX_FILE=7_000_000;
 const assert=(value,message)=>{if(!value)throw Error(message);};

 function manifestShape(m){
  assert(m&&m.version===1&&sha256.test(m.release),'无效的图册发布清单');
  assert(!m.commit || sha1.test(m.commit),'图册提交号无效');
  assert(m.files&&Object.keys(m.files).length===Object.keys(names).length,'图册发布清单不完整');
  for(const [k,[published,local]] of Object.entries(names)){
   const r=m.files[k];
   assert(r?.path===published&&r.local===local&&Number.isSafeInteger(r.size)&&r.size>0&&r.size<=MAX_FILE&&sha256.test(r.sha256),'清单文件不合法: '+k);
  }
  assert(core.reduce((n,k)=>n+m.files[k].size,0)<=maxCore,'图册核心目录过大');
  return m;
 }
 async function hash(subtle,bytes){
  const d=await subtle.digest('SHA-256',bytes);
  return Array.from(new Uint8Array(d),b=>b.toString(16).padStart(2,'0')).join('');
 }
 async function verifyManifest(subtle,m){
  assert(await hash(subtle,enc.encode(JSON.stringify(m.files)+'\n'))===m.release,'图册清单摘要不符');
 }
 async function checked(subtle,m,k,s){
  assert(typeof s==='string','图册文件缺失: '+k);
  const raw=enc.encode(s), v=m.files[k];
  assert(raw.length===v.size&&await hash(subtle,raw)===v.sha256,'图册文件不属于同一发布版本: '+k);
  return JSON.parse(s);
 }
 function companionShape(a){
  const c=a.compact,g=a.regions,s=a.stable,d=a.discovery,p=a.snapshots;
  assert(c?.v===1&&Array.isArray(c.collections?.flags)&&g?.version===1&&g.byId&&g.byName&&g.regions,'目录或地区资料格式有误');
  assert(c.collections.flags.length===Object.keys(g.byId).length&&c.collections.flags.every(x=>g.byName[x[0]]===x[7]&&g.byId[x[7]]),'地区分组不匹配');
  assert(Array.isArray(s?.icons)&&Array.isArray(p?.snapshots),'配置或快照资料格式有误');
  assert(d?.version===1&&Array.isArray(d.ids)&&['near','py','pins'].every(k=>Array.isArray(d[k])&&d[k].length===d.ids.length),'搜索索引格式有误');
  return a;
 }
 const toFiles=(keys,values)=>Object.fromEntries(keys.map((k,i)=>[k,values[i]]));
 function create(opts={}){
  const get=opts.fetch||root.fetch.bind(root), subtle=opts.subtle||root.crypto?.subtle;
  const host=opts.location||root.location;
  const preferred=opts.preferred||((host.hostname||'').endsWith('.chatgpt.site')?'remote':'local');
  const page=new URL('.',host.href).href;
  let cache=opts.storage;
  if(cache===undefined){try{cache=root.localStorage;}catch{cache=null;}}
  const budget=opts.budget||3200;
  const offline=()=>root.navigator?.onLine===false;
  const snapshotURL=new URL('.cgc-verified-gallery-v1',page).href;
  const snapshotCache=()=>root.caches?.open('cgc-gallery-v1:verified');
  async function saved(){
   let raw;
   try{raw=cache?.getItem(cacheKey);}catch{}
   let backup;
   try{backup=await (await snapshotCache())?.match(snapshotURL);}catch{}
   return [raw,backup];
  }
  async function request(url,signal,cap=MAX_FILE){
   const res=await get(url,{cache:url===api||url===new URL(manifestName,page).href?'no-store':'default',credentials:'omit',signal});
   assert(res.ok,'图册数据请求失败');
   const announced=res.headers?.get('content-length');
   if(announced)assert(Number(announced)<=cap,'图册数据超限');
   const s=await res.text();
   assert(s.length<=cap,'图册数据超限');
   return s;
  }
  function atLocal(m,k){
   return new URL(m.files[k].local,page).href;
  }
  async function candidate(mode){
   const ctl=new AbortController(), timer=setTimeout(()=>ctl.abort(),budget);
   try{
    let commit, prefix, manifest;
    if(mode==='remote'){
     const ref=JSON.parse(await request(api,ctl.signal,1_200_000));commit=ref?.object?.sha;
     assert(sha1.test(commit),'无法验证公开图册提交');
     prefix=repo+commit+'/';
     manifest=manifestShape(JSON.parse(await request(prefix+'docs/'+manifestName,ctl.signal,16000)));
     assert(!manifest.commit||manifest.commit===commit,'图册清单提交号冲突');
    }else{
     manifest=manifestShape(JSON.parse(await request(new URL(manifestName,page).href,ctl.signal,16000)));
     commit=manifest.commit||null;
    }
    await verifyManifest(subtle,manifest);
    const resolve=k=>mode==='remote'?prefix+manifest.files[k].path:atLocal(manifest,k);
    const raw=toFiles(core,await Promise.all(core.map(k=>request(resolve(k),ctl.signal,manifest.files[k].size))));
    const data=companionShape(toFiles(core,await Promise.all(core.map(k=>checked(subtle,manifest,k,raw[k])))));
    assert(!ctl.signal.aborted,'图册加载超时');
    return {manifest,commit,raw,data,mode};
   }finally{clearTimeout(timer);}
  }
  async function previous(){
   const [local,backup]=await saved();
   for(const value of [local,backup]){
    try{
     const stored=typeof value==='string'?value:await value?.text();
     assert(stored&&stored.length<maxCore*2+16000,'没有完整的上次可用版');
     const last=JSON.parse(stored), manifest=manifestShape(last.manifest);
     await verifyManifest(subtle,manifest);
     const data=companionShape(toFiles(core,await Promise.all(core.map(k=>checked(subtle,manifest,k,last.raw[k])))));
     return {manifest,commit:sha1.test(last.commit)?last.commit:null,mode:'previous',data};
    }catch{}
   }
   return null;
  }
  let pending=null;
  function load(){
   if(pending)return pending;
   pending=(async()=>{
    assert(subtle,'当前页面不支持安全的目录校验');
    if(offline()){
     const last=await previous();
     if(last)return last;
    }
    const modes=preferred==='remote'?['remote','local']:['local','remote'];
    const primary=await candidate(modes[0]).catch(()=>null);
    const current=primary||await candidate(modes[1]).catch(()=>null);
    if(current){
     const raw=JSON.stringify({manifest:current.manifest,raw:current.raw,commit:current.commit});
     try{cache?.setItem(cacheKey,raw);}catch{}
     try{await (await snapshotCache())?.put(snapshotURL,new root.Response(raw));}catch{}
     return current;
    }
    const last=await previous();
    if(last)return last;
    throw Error('暂时无法读取完整图册，原导入链接不受影响。');
   })();
   return pending;
  }
  async function file(k){
   assert(Object.hasOwn(names,k),'未知图册文件');
   const set=await load();
   if(Object.hasOwn(set.data,k))return set.data[k];
   const candidates=set.mode==='remote'?[repo+set.commit+'/'+set.manifest.files[k].path,atLocal(set.manifest,k)]
    :[atLocal(set.manifest,k),...(set.commit?[repo+set.commit+'/'+set.manifest.files[k].path]:[])];
   for(const url of new Set(candidates)){
    const ctl=new AbortController(), timeout=setTimeout(()=>ctl.abort(),budget);
    try{return await checked(subtle,set.manifest,k,await request(url,ctl.signal,set.manifest.files[k].size));}
    catch{}finally{clearTimeout(timeout);}
   }
   throw Error('暂时无法读取这一版的详细来源');
  }
  return {load,file,preferred};
 }
 const loader={create,names,core,manifestShape,cacheKey};
 if(typeof module==='object'&&module.exports)module.exports=loader;
 else root.CGCGalleryRelease=loader;
})(typeof globalThis==='object'?globalThis:window);
