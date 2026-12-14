"""Narrow palette repair: Laos flag's navy band, not the Qure LA historic variant."""
from argparse import ArgumentParser
from hashlib import sha1
from io import BytesIO
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from PIL import Image,ImageDraw
from build_regional_variants import AREA, ASSET, BASE, MANIFEST, fixed, git, load, rgb_hex, write
from finalize_map_silhouettes import tone, qa
from finalize_regional_colors import tint, white_contrast
from check_artwork_changes import EVIDENCE, image_path, slug

TABLE=f"{AREA}/Regional-Colors.json"
ASEAN="https://asean.org/wp-content/uploads/2020/10/flagspec_Lao-PDR-Flag-Specs.pdf"
NOTE="老挝 LA 采用旗面中间的深蓝条带作代表色；旗帜本体及 Qure LA 历史款不变。"

def files():
    book=load("Flags.json")
    rows={image_path(x["url"]):x for x in book["icons"]}
    p=load(MANIFEST)
    badge=next(x for x in p["icons"] if x.get("code")=="LA")
    shape=next(x for x in p["icons"] if x.get("region_code")=="LA")
    return book,rows,p,(badge,shape),rows[f"{AREA}/Flags/LA.png"]

def new_path(old): return f"{ASSET}/Laos/{Path(old).name}"
def color(flag,local):
    im=Image.open(BytesIO(fixed(flag["url"],local))).convert("RGBA")
    # Sample points in the central blue band and outside the white disk.
    pts=[im.getpixel((x,y))[:3] for x in (47,52,60,229,238,244) for y in (135,141,145,154)]
    pts=[p for p in pts if p[2]>1.18*p[0] and p[2]>1.11*p[1]]
    assert len(pts)>=16
    raw=tuple(sorted(p[i] for p in pts)[len(pts)//2] for i in range(3))
    # Keep the central stripe's navy character instead of boosting it to electric blue.
    return raw,(20,55,119),(51,105,183),(17,53,116)

def render(local):
    _,rows,_,both,flag=files(); reference,plate,top,bottom=color(flag,local)
    assert white_contrast(plate)>4.5
    for row in both:
        old=row["path"]; prev=Image.open(BytesIO(fixed(rows[old]["url"],local))).convert("RGBA")
        mask=prev.getchannel("A")
        if row.get("code")=="LA":
            im=tint(prev,plate)
        else:
            box=mask.getbbox(); a,b=box[1],box[3]
            im=Image.new("RGB",prev.size); d=ImageDraw.Draw(im)
            for y in range(a,b):
                f=(y-a)/max(1,b-a-1)
                d.line((0,y,287,y),fill=tuple(round(p*(1-f)+q*f) for p,q in zip(top,bottom)))
            im.putalpha(mask)
            qa(im,"LA")
        assert mask.tobytes()==im.getchannel("A").tobytes() and im.size==(288,288)
        file=Path(new_path(old)); file.parent.mkdir(exist_ok=True,parents=True)
        assert local or not file.exists(),file
        im.save(file,compress_level=8)
    print("Laos navy reference",rgb_hex(reference),"badge",rgb_hex(plate),"map",rgb_hex(top),rgb_hex(bottom))

def activate(asset,base):
    assert git("rev-parse","HEAD").decode().strip()==asset
    book,rows,p,both,flag=files(); reference,plate,top,bottom=color(flag,False)
    e=load(EVIDENCE); archive=load("archived-source-evidence.json"); colors=load(TABLE)
    today=datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
    changes=[]
    for item in both:
        old=item["path"]; new=new_path(old); row=rows[old]
        raw=fixed(row["url"]); blob=sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
        assert blob==git("rev-parse",f"{base}:{old}").decode().strip()
        archive[old]={"blob":blob,"pinned_image":row["url"],"source":item["source"],"note":"保留老挝 LA 上一版固定图。"}
        changes.append({"old":old,"new":new,"previous_image":row["url"]})
        row["url"]=BASE+asset+"/"+new
        item["path"]=new;item["palette_previous"]=changes[-1]["previous_image"]
        item["palette_reference"]=flag["url"];item["flag_specification"]=ASEAN
        item["reference_color"]=rgb_hex(reference)
        if item.get("code"):item["final_plate_top"]=rgb_hex(plate)
        else:item.update(foreground_top=rgb_hex(top),foreground_bottom=rgb_hex(bottom))
        item["treatment"]+="；"+NOTE+" 保留原字形或地图轮廓、比例与透明边缘。"
        art=git("rev-parse",f"{asset}:{new}").decode().strip()
        e["reviews"]["flag:"+item["name"]]={"fingerprint":slug([row["url"],new,art]),"status":"source-only",
                "source":item["source"],"reviewed_on":today,"note":NOTE}
    colors["regions"]["LA"].update(reason=NOTE,flag_primary_sample=rgb_hex(reference),matched_plate_top=rgb_hex(plate),edited=changes)
    write(MANIFEST,p);write("Flags.json",book);write(EVIDENCE,e);write("archived-source-evidence.json",archive);write(TABLE,colors)

if __name__=="__main__":
    ap=ArgumentParser();s=ap.add_subparsers(dest="cmd",required=True)
    q=s.add_parser("render");q.add_argument("--local-preview",action="store_true")
    p=s.add_parser("activate");p.add_argument("--base",required=True);p.add_argument("--asset",required=True)
    x=ap.parse_args()
    if x.cmd=="render":render(x.local_preview)
    else:activate(x.asset,x.base)
