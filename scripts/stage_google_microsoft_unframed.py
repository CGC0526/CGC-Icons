import json
from pathlib import Path
from stage_reference_geometry import exact_png,fixed,asset_path
p=Path('IconSet/Qure-Color-Apps/Sources.json')
data=json.loads(p.read_text())
row=next(r for r in data['icons'] if r['icon_id']=='app-one-drive')
assert row['catalog_section']=='Microsoft' and row['method']=='redrawn' and not row.get('corner_box')
raw=exact_png(fixed(row['url']))
a=raw.getchannel("A")
box=a.getbbox()
assert (sum(a.histogram()[128:])/512**2)<.5 and box[3]-box[1]<.66*(box[2]-box[0])
row['unframed_reference_image']=row['url']
p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
