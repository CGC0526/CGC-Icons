"""One-time CGC square-plate resize. Reads verified pins; publish generated paths only."""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote
import argparse, io, hashlib, json, os, re, subprocess, sys
from collections import Counter
from PIL import Image
import numpy as np
root=Path.cwd()
sys.path.insert(0,str(root/'scripts'))
from apple_photo_corner import PROFILE,STENCIL_PROFILE,mask
from migrate_photo_corners import apply_mask
from fit_app_motif import adjust
from reference_geometry import reference_owner
from check_artwork_changes import slug
from cgc.registry import identity, registry
M='IconSet/Qure-Color-Apps/Sources.json'
A='artwork-review.json'
H='archived-source-evidence.json'
L='scripts/cgc/protected.json'
PREFIX='https://raw.githubusercontent.com/CGC0526/CGC-Icons/'
OUT='IconSet/Qure-Color-Apps/Continuous/Plate480'
FR=(24,24,488,488)
TO=(16,16,496,496)
assert str(root).startswith('/')
OLD_REF='d4d492d8359de4ebaa6db9c15a8d3e1170581bd7'
assert re.fullmatch(r'[a-f0-9]{40}',OLD_REF)
NOTE='现用统一方底由 464 放大至 480 px，四边各留 16 px；保留原图色彩、圆角关系和固定旧地址。'
read=lambda p:json.loads(Path(p).read_bytes())
def write(p,v):
    Path(p).write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def git(*a):return subprocess.check_output(['git',*a])
def gh(raw):return hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()
def pin(url):
    if not url.startswith(PREFIX):raise ValueError(url)
    ref,p=unquote(url[len(PREFIX):]).split('/',1)
    if not re.fullmatch('[a-f0-9]{40}',ref) or not p.startswith('IconSet/Qure-Color-Apps/') or '..' in p.split('/'):raise ValueError(url)
    return ref,p
@lru_cache(maxsize=4)
def original_mask(box):return np.asarray(mask((512,512),box))
def bbox(A):
    y,x=np.where(A>=128)
    if not len(y):raise ValueError('empty alpha')
    return (int(x.min()),int(y.min()),int(x.max()+1),int(y.max()+1))
def select(rows,config):
    assert config['base']==OLD_REF and config['geometry']==[464,480]
    chosen={x['id']:x for x in config['rows']}
    assert len(chosen)==len(config['rows'])
    db={x['icon_id']:x for x in rows}
    for i,z in chosen.items():
        assert i in db and db[i]['url']==z['pin'] and re.fullmatch('[a-z0-9-]+',i)
        pin(z['pin'])
    return [db[k] for k in sorted(chosen)]
def rescale(a):
    # Pillow's RGBA Lanczos uses associated alpha. Borrow no pixels from outside
    # the old bounding square; white and dark edge compositing were checked.
    panel=a.crop(FR).resize((480,480),Image.Resampling.LANCZOS)
    b=Image.new('RGBA',(512,512))
    b.paste(panel,TO)
    return b
def maybe_fit(r,b):
    # Only an isolated, full-opacity foreground against a proven flat plate
    # may be adjusted independently. For wide/heavy foreground retain its old
    # optical size while increasing the panel. Fine marks follow the panel.
    if any((reference_owner(r),r.get('parallel_frame_reference'),r.get('motif_fit'),
            r.get('style') in ('user-screenshot','screenshot-rebuild','user-authorized-refinement','built-in-appearance','classic-alternate'),
            r.get('source','').startswith('用户提供'))):return b,None
    im=np.array(b.crop(TO).resize((96,96),Image.Resampling.LANCZOS),dtype=np.int16)
    perimeter=np.concatenate((im[9:13,26:70].reshape(-1,4),im[83:87,26:70].reshape(-1,4),im[26:70,9:13].reshape(-1,4),im[26:70,83:87].reshape(-1,4)))
    bg=np.median(perimeter[:,:3],axis=0)
    if np.any(perimeter[:,3]<252) or np.percentile(np.max(np.abs(perimeter[:,:3]-bg),axis=1),99)>3:return b,None
    # Verify the entire inset against the background, not just the logo-sized core.
    q=(np.max(np.abs(im[:,:,:3]-bg),axis=2)>10)&(im[:,:,3]>=251)
    ys,xs=np.nonzero(q)
    if len(xs)<1320:return b,None
    x,y,xx,yy=(int(xs.min()),int(ys.min()),int(xs.max()+1),int(ys.max()+1))
    if min(x,y,96-xx,96-yy)<14 or max(xx-x,yy-y)<65:return b,None
    if float(q.sum())/((xx-x)*(yy-y))<.37:return b,None
    if max(abs(x+xx-96),abs(y+yy-96))>10:return b,None
    m=[(x-2)/96,(y-2)/96,(xx+2)/96,(yy+2)/96]
    try:
        v=adjust(b,TO,m,464/480,0,0)
    except ValueError:
        return b,None
    # The adjustment may change interpolation, not alpha or outer panel.
    assert np.array_equal(np.asarray(b)[:,:,3],np.asarray(v)[:,:,3])
    area=(np.asarray(b)!=np.asarray(v)).any(axis=2)
    assert not area[:42].any() and not area[-42:].any() and not area[:,:42].any() and not area[:,-42:].any()
    return v,m
def asset(row,render,preview_out,allowed_independent=None):
    uid=row['icon_id'];fp,p=pin(row['url']); data=git('show',fp+':'+p)
    im=Image.open(io.BytesIO(data),formats=('PNG',)).convert('RGBA')
    a=np.array(im); alpha=a[:,:,3]
    assert im.size==(512,512) and bbox(alpha)==FR,uid
    center=alpha>=128
    edge=min(center[25,151:361].mean(),center[486,151:361].mean(),center[151:361,25].mean(),center[151:361,486].mean())
    target=original_mask(FR)>=128
    assert edge>=.63 and center.sum()/(464*464)>=.82 and (center&target).sum()/(center|target).sum()>=.87,uid
    b=rescale(im)
    profile=row.get('layout_profile')
    if profile==PROFILE:
        assert np.array_equal(alpha,original_mask(FR)),uid
        b=apply_mask(b,TO) or b
        assert np.array_equal(np.asarray(b)[:,:,3],original_mask(TO)),uid
    elif profile==STENCIL_PROFILE:
        b=apply_mask(b,TO,stencil=True) or b
    else:
        assert not profile,uid
    # A default small square icon follows the panel by a uniform 3.45%;
    # an explicitly approved isolated motif can keep its prior absolute size.
    b,fit=(maybe_fit(row,b) if allowed_independent is None or uid in allowed_independent else (b,None))
    if allowed_independent and uid in allowed_independent:assert fit is not None,uid
    out=np.asarray(b); assert bbox(out[:,:,3])==TO,uid
    # Verify no alpha geometry is unexpectedly lost by the resample.
    new_sum=float((out[:,:,3]>=128).sum())
    assert abs(new_sum/float(center.sum())-(480/464)**2)<.023,uid
    bp=Path(f'{OUT}/{uid}.png')
    if render:
        bp.parent.mkdir(parents=True,exist_ok=True)
        assert not bp.exists(),bp
        b.save(bp,'PNG',compress_level=6)
        blob=gh(bp.read_bytes())
    else:blob=None
    if preview_out:
        preview_out.mkdir(parents=True,exist_ok=True)
        im.save(preview_out/f'{uid}-old.png');b.save(preview_out/f'{uid}-new.png')
    return {'id':uid,'old':row['url'],'old_blob':gh(data),'new':str(bp),'blob':blob,'fit':fit,'name':row['name']}
def render_group(config,manifest,preview=None,limit=None,approved=None):
    assert git('rev-parse','HEAD').decode().strip()==OLD_REF or not manifest
    R=select(read(M)['icons'],config)
    if limit:R=[r for r in R if r['icon_id'] in limit]
    with ThreadPoolExecutor(max_workers=8) as ex:result=list(ex.map(lambda r:asset(r,bool(manifest),preview,approved),R))
    if manifest:write(manifest,result)
    print('prepared',len(result),Counter(bool(x['fit']) for x in result),flush=True)
    return result
def record(manifest,asset_sha):
    assert asset_sha==git('rev-parse','HEAD').decode().strip()
    paths=git('diff','--name-only',OLD_REF,asset_sha).decode().splitlines()
    plan={x['id']:x for x in read(manifest)}
    assert set(paths)=={v['new'] for v in plan.values()}
    app=read(M);audit=read(A);archive=read(H);policy=read('catalog-policy.json')
    assert not set(plan)&set(policy['stable_links_by_id'])
    proof={}
    for row in app['icons']:
        i=row['icon_id']; z=plan.get(i)
        if not z:continue
        prev=row['url'];rev,old=pin(prev)
        raw=git('show',f'{rev}:{old}')
        assert z['old']==prev and z['old_blob']==gh(raw) and old!=z['new']
        new=z['new']
        digest=git('rev-parse',f'{asset_sha}:{new}').decode().strip()
        assert digest==z['blob'] and z['blob']==gh(Path(new).read_bytes())
        if old not in archive and git('rev-parse',f'{OLD_REF}:{old}').decode().strip()==gh(raw):
            archive[old]={'blob':gh(raw),'pinned_image':prev,'source':row.get('source_page') or row['source'],'note':'底板放大前的固定旧图，继续可用。'}
        url=PREFIX+asset_sha+'/'+new
        row['url']=url
        if row.get('layout_profile'):
            row['corner_box']=list(TO)
        row['plate_scale_review']={'from':prev,'bounds':list(TO),'mode':'保持主体原视觉尺寸' if z['fit'] else '整图等比、保持内部比例'}
        text=NOTE+('独立图案保持原视觉大小。' if z['fit'] else '整图等比，图案相对底板关系不变。')
        row['treatment']=(str(row.get('treatment') or '').rstrip('。；')+'；'+text).lstrip('；')
        audit['reviews']['app:'+row['name']]={'fingerprint':slug([url,new,digest]),'status':'source-only',
                       'source':prev,'reviewed_on':'2026-12-17','note':text}
        proof[i]=url
    assert len(proof)==len(plan)
    write(M,app);write(A,audit);write(H,archive)
def update_lock(manifest):
    # Change fingerprints for only the explicitly authorized same-ID edits;
    # continue to protect every transitioned entry at its new exact pin.
    rows=registry();p=read(L);changed={r['id'] for r in read(manifest)}
    for k in changed&set(p):p[k]=identity(rows[k])
    write(L,p)
def export_discovery(folder):
    folder.mkdir(parents=True,exist_ok=True); (folder/'objects').mkdir(exist_ok=True)
    records=registry()
    from cgc.registry import blobs
    for key, raw in blobs(records):
        d=hashlib.sha256(raw).hexdigest();records[key]['sha256']=d
        target=folder/'objects'/f'{d}.png'
        if not target.exists():target.write_bytes(raw)
    write(folder/'registry.json',records)
def main():
    p=argparse.ArgumentParser();sp=p.add_subparsers(dest='mode',required=True)
    for mod in ('render','preview'):
        s=sp.add_parser(mod);s.add_argument('--config',type=Path,required=True)
        s.add_argument('--manifest',type=Path);s.add_argument('--preview-out',type=Path);s.add_argument('--limit',type=Path);s.add_argument('--approved',type=Path)
    a=sp.add_parser('activate');a.add_argument('--manifest',type=Path,required=True);a.add_argument('--asset-sha',required=True)
    l=sp.add_parser('lock');l.add_argument('--manifest',type=Path,required=True)
    d=sp.add_parser('export-discovery');d.add_argument('--output',type=Path,required=True)
    o=p.parse_args()
    if o.mode in ('render','preview'):
        assert (o.mode=='render')==bool(o.manifest)
        render_group(read(o.config),o.manifest,o.preview_out,set(read(o.limit)) if o.limit else None,set(read(o.approved)) if o.approved else None)
    elif o.mode=='activate':record(o.manifest,o.asset_sha)
    elif o.mode=='lock':update_lock(o.manifest)
    elif o.mode=='export-discovery':export_discovery(o.output)
if __name__=='__main__':main()
