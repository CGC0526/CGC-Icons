import json,math,collections
from pathlib import Path
import numpy as np
from PIL import Image,ImageColor
from concurrent.futures import ThreadPoolExecutor
M1=np.array([[.4122214708,.5363325363,.0514459929],[.2119034982,.6806995451,.1073969566],[.0883024619,.2817188376,.6299787005]])
M2=np.array([[.2104542553,.7936177850,-.0040720468],[1.9779984951,-2.4285922050,.4505937099],[.0259040371,.7827717662,-.8086757660]])
I1=np.linalg.inv(M1);I2=np.linalg.inv(M2)
def lo(x):x=np.asarray(x)/255.;return np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4)
def tolab(x):return np.cbrt(lo(x)@M1.T)@M2.T
def fromlab(l):return ((np.asarray(l)@I2.T)**3)@I1.T
def torbg(x):x=np.maximum(x,0);return np.clip(np.where(x<=.0031308,x*12.92,1.055*x**(1/2.4)-.055),0,1)*255
def y(rgb):return lo(rgb)@np.array([.2126,.7152,.0722])
def hue(v):v=np.asarray(v);return np.degrees(np.arctan2(v[...,2],v[...,1]))%360
def hd(a,b):return abs((a-b+180)%360-180)
def c(v):return np.hypot(np.asarray(v)[...,1],np.asarray(v)[...,2])
def hx(v):return '#'+''.join('%02x'%q for q in np.clip(np.rint(v),0,255).astype(int))
def imfile(name):return np.asarray(Image.open(Path('img')/(name+'.png')).convert('RGBA'))
def bases(im):
 a=im[:,:,3];color=im[:,:,:3]; yy,xx=np.where(a>=252)
 if len(xx)<500:raise ValueError('plate insufficient opacity')
 x0,x1,y0,y1=int(xx.min()),int(xx.max()),int(yy.min()),int(yy.max())
 xa=list(range(round(x0+(x1-x0)*.095),round(x0+(x1-x0)*.21)))
 xb=list(range(round(x0+(x1-x0)*.79),round(x0+(x1-x0)*.905)))
 spans=[];rows=[]
 for t in range(y0,y1+1):
  vals=[tuple(v) for v,alpha in zip(color[t,xa+xb],a[t,xa+xb]) if alpha>=252 and (max(v)-min(v)>=19 or max(v)<175)]
  if vals:
   rows.append(t);spans.append(collections.Counter(vals).most_common(1)[0][0])
 if len(rows)<30:raise ValueError('plate color sides unavailable')
 base=np.array([np.interp(np.arange(a.shape[0]),rows,np.asarray(spans)[:,z]) for z in range(3)]).T
 return base,(x0,y0,x1,y1)
def flagpal(im):
 a=im[:,:,3];x=im[::2,::2,:3][a[::2,::2]>=250]
 lab=tolab(x);h=hue(lab); chrom=c(lab); good=(chrom>.046)&(lab[:,0]>.20)
 bins=np.arange(360)
 denom=len(x)
 g=[]
 # find independent hue peaks, not average of different bands.
 while good.sum()>max(12,denom*.009) and len(g)<7:
  total=np.bincount(np.rint(h[good]).astype(int)%360,minlength=360)
  score=sum(np.roll(total,l) for l in range(-11,12))
  peak=np.argmax(score)
  ix=good&(hd(h,peak)<=16)
  if not ix.any():break
  mid=np.median(lab[ix],axis=0)
  g.append(dict(h=round(float(hue(mid)),1),share=round(float(ix.sum()/denom),4),color=hx(torbg(fromlab(mid))),lab=mid.tolist()))
  good&=~ix
 return sorted(g,key=lambda x:-x['share'])
def one(p):
 b=imfile(p['board']);base,bb=bases(b);lo0,hi=bb[1],bb[3];hh=hi-lo0
 r=base[round(lo0+hh*.51)]; rb=tolab(r);pf=flagpal(imfile(p['flag'])) if p['flag'] else []
 near=min(pf,key=lambda q:hd(q['h'],hue(rb))) if pf else None
 rs=p['metadata'].get('final_plate_top') or p['metadata'].get('reference_color')
 return dict(key=p['key'],name=p['name'],bbox=bb,plate=hx(r),plate_top=hx(base[round(lo0+hh*.25)]),plate_bottom=hx(base[round(lo0+hh*.76)]),plate_lab=rb.tolist(),plate_h=round(float(hue(rb)),1),palette=pf,
  hue_diff=round(float(hd(near['h'],hue(rb))),1) if near else None,near=near,source=p.get('flag_url'),prior_metadata_reference=rs,board=p['board'],flag=p['flag'],contrast=round(float(1.05/(y(r)+.05)),3))
import hashlib, re, sys, subprocess
from urllib.parse import urlsplit,unquote,quote
from concurrent.futures import ProcessPoolExecutor
ROOT='IconSet/Qure-Color-Area-Extended'
TARGET=ROOT+'/Regional/Bright'
RAW='https://raw.githubusercontent.com/CGC0526/CGC-Icons/'
ALLOWED=['CO','BN','VA','VI','NU','BE','ES-CT','AM','IN','AR','FI','MO']
def sourcepath(u):
 q=urlsplit(u)
 p=unquote(q.path).split('/',4)
 if q.scheme!='https' or q.hostname!='raw.githubusercontent.com' or p[1:3]!=['CGC0526','CGC-Icons'] or len(p)!=5 or not re.fullmatch(r'[0-9a-f]{40}',p[3]) or not p[4].startswith(ROOT+'/'):
  raise ValueError('not a pinned library asset: '+u)
 return p[4]
def hash0(v):return hashlib.sha256(v).hexdigest()
def white(bright_rgb):
 return 1.05/(y(bright_rgb)+.05)
def render_board(im, plan):
 row,bb=bases(im); old=im[:,:,:3].astype(float);alpha=im[:,:,3];sy,ey=bb[1],bb[3];h=ey-sy
 lab=tolab(row)
 phase=(np.arange(len(row))-sy)/h
 taper=np.clip(phase,0,1)
 # The side plate is regenerated row by row. Raise shadows more than highlights.
 lift=np.maximum(0,plan['gain']*(.56+.66*taper))
 L=lab[:,0]+lift
 theta=np.radians(hue(lab)+plan['shift'])
 chrom=c(lab)
 mult=1.+plan['chroma']*(.9+.12*taper)
 ca=chrom*mult
 newlab=np.stack([L,np.cos(theta)*ca,np.sin(theta)*ca],axis=1)
 # Gamut-map by reducing chroma, never change the chosen hue to reach a target RGB.
 for n in range(8):
  rgbx=fromlab(newlab);bad=(np.min(rgbx,axis=1)<0)|(np.max(rgbx,axis=1)>1)
  if not np.any(bad):break
  newlab[bad,1:]*=.965
 # Allow a brighter top/bottom presentation except where small white letters need the background contrast.
 mid_zone=(phase>=.255)&(phase<=.745)
 old_con=white(row)
 cap=np.where(mid_zone,np.maximum(y(row),1.05/4.55-.05),np.maximum(y(row),1.05/3.95-.05))
 # On very light existing plates, don't worsen the original readability.
 lo0=np.minimum(lab[:,0]-.035,newlab[:,0]);hi0=newlab[:,0].copy()
 for n in range(13):
  m=(lo0+hi0)/2; newlab[:,0]=m
  light=fromlab(newlab)@np.array([.2126,.7152,.0722])
  good=light<=cap
  lo0=np.where(good,m,lo0);hi0=np.where(good,hi0,m)
 newlab[:,0]=lo0
 new=torbg(fromlab(newlab))
 # White letter coverage is recovered from the old plate and carried over unchanged.
 B=row[:,None,:];T=new[:,None,:];axis=255-B
 cov=np.clip(np.sum((old-B)*axis,axis=2,keepdims=True)/np.maximum(1,np.sum(axis*axis,axis=2,keepdims=True)),0,1)
 protect=((np.max(old,axis=2)-np.min(old,axis=2)<18)&(np.min(old,axis=2)>225))
 pr=(alpha==0)|protect
 rgb=np.where(pr[:,:,None],old,old+(T-B)*(1-cov))
 z=np.empty_like(im);z[:,:,:3]=np.clip(np.rint(rgb),0,255).astype(np.uint8);z[:,:,3]=alpha
 assert np.array_equal(z[:,:,3],alpha) and np.array_equal(z[pr],im[pr])
 mid=round(sy+h*.51)
 a=np.argsort(phase)
 c0=float(white(row[mid]));c1=float(white(new[mid]))
 dl=float(tolab(new[mid])[0]-lab[mid,0])
 avg=float(np.mean(tolab(new[sy+10:ey-9])[:,0]-lab[sy+10:ey-9,0]))
 return z,dict(old=hx(row[mid]),new=hx(new[mid]),top=hx(new[sy+20]),delta=round(dl,5),mean_delta=round(avg,5),old_contrast=round(c0,4),new_contrast=round(c1,4), alpha_hash=hash0(alpha.tobytes()), pixel_hash=hash0(z.tobytes()))
def choose(m):
 a=m['near'];cur=m['plate_lab'];
 if m['key']=='ES-CT':a=max(m['palette'],key=lambda z:z['share'])
 delta=cur[0]-a['lab'][0]
 hdis=(a['h']-m['plate_h']+180)%360-180
 # For named gold/orange hues already selected by the icon system, stay in that family.
 chroma0=float(c(cur)); wanted=float(c(a['lab']))
 ratio=np.clip(wanted/max(.035,chroma0)-1,-.09,.22)
 shift=float(np.clip(hdis*.44,-9,9))
 gain=.047+.035*min(1,max(0,-delta)/.25)
 if delta>.06:gain-=.007
 if m['key'] in {'JP','HK','CN'}:shift=0.;ratio=0.;gain=min(gain,.041)
 return dict(key=m['key'],name=m['name'],hue_reference=a['color'],flag_sha=None,gain=round(gain,6),shift=round(shift,6),chroma=round(float(ratio*.30),6))
def plan_local():
 q=json.load(open('color-measure.json'));p={t['key']:t for t in json.load(open('pairs.json'))};out={};keep=[]
 dst=Path('rendered');dst.mkdir(exist_ok=True)
 for m in q:
  if m['key']=='QURE-LA':keep.append((m['key'],'historical Qure artwork'));continue
  plan=choose(m); t=p[m['key']]
  f=Path('img')/(t['board']+'.png');flag=Path('img')/(t['flag']+'.png')
  ini=imfile(t['board']);a,rr=render_board(ini,plan)
  if rr['mean_delta']<=.003 or rr['new_contrast']<min(4.5,rr['old_contrast'])-.024:
   keep.append((m['key'],rr));continue
  plan.update(previous=t['board_url'],flag=t['flag_url'],old_sha=hash0(f.read_bytes()),flag_sha=hash0(flag.read_bytes()),measurement=rr)
  out[m['key']]=plan
  Image.fromarray(a,'RGBA').save(dst/('code-'+m['key'].lower()+'.png'),compress_level=8)
 Path('bright-plan.json').write_text(json.dumps(out,ensure_ascii=False,separators=(',',':'))+'\n')
 Path('bright-keep.json').write_text(json.dumps(keep,ensure_ascii=False,indent=2))
 print('edits',len(out),'kept',keep)
 ar=list(out.values())
 print('median OKL',np.median([x['measurement']['mean_delta'] for x in ar]),'delta min',min(x['measurement']['mean_delta'] for x in ar),'median contrast',np.median([x['measurement']['new_contrast'] for x in ar]))
 print('Before/after',[(k,x['measurement']['old'],x['measurement']['new'],x['measurement']['new_contrast']) for k,x in out.items() if k in ('CO','BN','MO','DE','AR','JP','BR','FI','LA','NP')])
def book():
 data=json.loads(Path('Flags.json').read_text());r=json.loads(Path(ROOT+'/Regional-Sources.json').read_text());return data,r,{x['name']:x for x in data['icons']},{x.get('code'):x for x in r['icons'] if x.get('catalog_section')=='地区缩写'}
def check_loaded(plan,by,row):
 assert plan['name']==row['name'] and by[row['name']]['url']==plan['previous'],plan
 fp=Path(sourcepath(plan['flag']));old=Path(row['path'])
 assert old.as_posix()==sourcepath(plan['previous'])
 assert hash0(old.read_bytes())==plan['old_sha'] and hash0(fp.read_bytes())==plan['flag_sha'],plan['key']
 return old
def loadplans():
 import glob
 out={}
 for f in sorted(glob.glob('.regional-bright-input-*.json')):
  x=json.loads(Path(f).read_text());assert not set(out)&set(x)
  out.update(x)
 return out
def do_render():
 plans=loadplans();d,r,by,rows=book()
 assert len(plans)>=200 and len(plans)<=270
 for k,p in plans.items():
  path=check_loaded(p,by,rows[k]);a=np.asarray(Image.open(path).convert('RGBA'))
  new,m=render_board(a,p)
  assert m['pixel_hash']==p['measurement']['pixel_hash'],(k,m,p['measurement'])
  dst=Path(TARGET)/('code-'+k.lower()+'.png')
  assert not dst.is_file(),dst
  dst.parent.mkdir(parents=True,exist_ok=True);Image.fromarray(new,'RGBA').save(dst,compress_level=8)
 print('rendered',len(plans),'source-locked image variants')
def write(p,v):Path(p).write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
def do_activate(pin):
 from scripts.check_artwork_changes import slug
 assert re.fullmatch(r'[a-f0-9]{40}',pin)
 plans=loadplans();d,r,by,rows=book()
 reviews=json.loads(Path('artwork-review.json').read_text())
 for k,p in plans.items():
  row=rows[k]; old=check_loaded(p,by,row)
  new=Path(TARGET)/('code-'+k.lower()+'.png')
  blob=subprocess.check_output(['git','hash-object',str(new)],text=True).strip()
  u=RAW+pin+'/'+quote(new.as_posix(),safe='/')
  it=by[row['name']];it['url']=u;m=p['measurement']
  row.update(path=new.as_posix(),previous_brightness_image=p['previous'],palette_reference=p['flag'],plate_sample_center=m['new'],final_plate_top=m['top'],plate_reference_color=p['hue_reference'])
  row['treatment']+='；本次按对应旗面的单一代表色微调色相并提亮中间调、抬升暗部；保护白色字形及原透明边缘，尺寸不变。'
  reviews['reviews']['flag:'+row['name']]={'fingerprint':slug([u,new.as_posix(),blob]),'status':'source-only','source':p['flag'],'reviewed_on':'2026-12-15','note':'与当前旗帜固定图配对，保留单一色相，提亮底板，原固定链接保留。'}
 assert len(d['icons'])==809 and sum('/Regional/Bright/' in r['url'] for r in d['icons'])==len(plans)
 d['description']='Powered by CGC · 更新日期：2026-12-15'
 write('Flags.json',d);write(ROOT+'/Regional-Sources.json',r);write('artwork-review.json',reviews)
 print('active changes',len(plans))
if __name__=='__main__':
 if sys.argv[1]=='local':plan_local()
 if sys.argv[1]=='render':do_render()
 if sys.argv[1]=='activate':do_activate(sys.argv[2])
