// Apply the same Qure flag-face display filter to existing, vetted artwork.
// Dependencies: Node.js 18+ and ImageMagick (convert). No image is resampled.
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const root = path.resolve(__dirname, '..');
const area = 'IconSet/Qure-Color-Area-Extended';
const output = area + '/Flags/QureStyle/QureLight';
const local = (p) => path.join(root, p);
const json = (p) => JSON.parse(fs.readFileSync(local(p), 'utf8'));
const raw = (p) => execFileSync('convert', [local(p), '-depth', '8', 'rgba:-']);
const median = (a) => a.sort((x,y) => x-y)[Math.floor(a.length/2)];
function spans(pixels,w,h,threshold=128) {
  let l=w,r=-1,t=h,b=-1;
  for(let y=0;y<h;y++) for(let x=0;x<w;x++) if(pixels[(y*w+x)*4+3]>=threshold) {
    l=Math.min(l,x); r=Math.max(r,x); t=Math.min(t,y); b=Math.max(b,y);
  }
  if (r<l) throw Error('No flag face');
  return {l,r,t,b};
}
function reference() {
  // Sample the unprinted white field in the actual Qure Canada flag.
  const p=raw(area+'/Regional/QureOriginal/CA.png');
  if(p.length!==144*144*4) throw Error('Original changed');
  const {t,b}=spans(p,144,144,250);
  return [0,.25,.5,.75,1].map(q=>{
    const y=Math.round(t+q*(b-t));
    const v=[36,37,38,39,104,105,106,107].map(x=>p[(y*144+x)*4]);
    return median(v);
  });
}
function interp(values,n) {
  const i=Math.min(values.length-2,Math.floor(n*(values.length-1)));
  const f=n*(values.length-1)-i;
  return values[i]*(1-f)+values[i+1]*f;
}
function filtered(p, whites) {
  const w=288,h=288;
  if(p.length!==w*h*4) throw Error('Expected 288 px artwork');
  const {t,b}=spans(p,w,h);
  const out=Buffer.from(p);
  for(let y=t-3;y<=b+3;y++) {
    if(y<0||y>=h) continue;
    const n=Math.min(1,Math.max(0,(y-t)/(b-t)));
    // Wide top-to-bottom luminosity change plus a faint upper light;
    // additive neutral light and shared channel gain leave hue unchanged.
    const light = .072*(1-2*n) + .017*Math.exp(-Math.pow(n/.23,2));
    const white=interp(whites,n);
    for(let x=0;x<w;x++) {
      const i=(y*w+x)*4;
      if(!p[i+3]) continue;
      const lo=Math.min(p[i],p[i+1],p[i+2]), hi=Math.max(p[i],p[i+1],p[i+2]);
      const chroma=(hi-lo)/Math.max(1,hi);
      const neutral=Math.pow(Math.max(0,1-chroma/.46),2);
      // The highlight shoulder replaces the earlier clipped whites, rather
      // than applying another dark layer. It leaves fine, high-contrast ink.
      const zone=Math.min(1,Math.max(0,(hi-206)/38));
      const shoulder=.78*neutral*zone*zone*(3-2*zone);
      const shift=light*(.32*hi+36);
      const commonShift=shift*(1-shoulder)+(white-hi)*shoulder;
      // Soft headroom for highly saturated highlights, no hard band/clipping.
      const over=Math.max(0,hi+commonShift-255);
      const gain=1-over/Math.max(1,hi);
      for(let c=0;c<3;c++){
        const v = commonShift>=0 ? p[i+c]*gain+commonShift : p[i+c]*(1+commonShift/Math.max(1,hi));
        out[i+c]=Math.max(0,Math.min(255,Math.round(v)));
      }
    }
  }
  return out;
}
if(require.main===module) {
  const cov=json(area+'/coverage.json').qure_style_references;
  const rows=json('Flags.json').icons.filter(r=>r.style==='qure-style-flag');
  const whites=reference();
  fs.mkdirSync(local(output),{recursive:true});
  const plan=rows.map(r=>{
    const old=decodeURIComponent(new URL(r.url).pathname.split('/').slice(4).join('/'));
    const file=path.basename(old), code=file.slice(0,-4);
    if(cov[code]?.image!==old) throw Error('Unexpected flag: '+old);
    const next=output+'/'+file, from=raw(old), to=filtered(from,whites);
    if(to.equals(from)) throw Error('No change for '+code);
    execFileSync('convert',['-size','288x288','-depth','8','rgba:-','-strip','-define',
      'png:compression-level=6','PNG32:'+local(next)],{input:to});
    const check=raw(next);
    for(let i=3;i<check.length;i+=4) if(check[i]!==from[i]) throw Error('Alpha differs: '+code);
    if(!check.equals(to)) throw Error('Raster round trip differs: '+code);
    return {code,old,next,url:r.url,name:r.name};
  });
  if(plan.length!==Object.keys(cov).length || new Set(plan.map(r=>r.code)).size!==plan.length ||
      !plan.some(r=>r.code==='NP')) throw Error('Scope mismatch');
  fs.writeFileSync(process.argv[2],JSON.stringify(plan,null,2)+'\n');
  console.log(JSON.stringify({referenceWhite:whites, adjusted:plan.length}));
}
module.exports={filtered,reference,spans};
