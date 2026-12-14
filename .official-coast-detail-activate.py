import json
from pathlib import Path
from subprocess import check_output
from scripts.check_artwork_changes import slug
A=Path('IconSet/Qure-Color-Area-Extended')
D=A/'Regional'/'OfficialCoasts'
HEAD=check_output(['git','rev-parse','HEAD'],text=True).strip()
raw='https://raw.githubusercontent.com/CGC0526/CGC-Icons/'
def read(p):return json.loads(Path(p).read_text())
def write(p,v):Path(p).write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
maps=read(D/'Sources.json')
F=read('Flags.json'); R=read(A/'Regional-Sources.json'); W=read('artwork-review.json')
by={x['name']:x for x in F['icons']}
for row in R['icons']:
 code=row.get('region_code')
 if code not in maps or row.get('catalog_section') != '地图轮廓':continue
 x=by[row['name']]; m=maps[code]; before=x['url']; path=D/f'shape-{code.lower()}.png'
 x['url']=raw+HEAD+'/'+path.as_posix()
 row.update(path=path.as_posix(),source=m['source'],source_version=m['source_version'],treatment=m['note'],artwork_credit=m['credit'],island_inset=m['map_insets'],previous_detail_image=before,previous_geometry_source=row['source'],detail_references=m['references'],detail_features=['真实岸线','主岛及代表性近岸离岛'],optical_fit={'visible_bounds':m['bounds']})
 for k in ('source_collection','source_features','silhouette_pixels_32','source_asset','gradient_stops','foreground_top','foreground_bottom','gradient_style'):row.pop(k,None)
 blob=check_output(['git','hash-object',path.as_posix()],text=True).strip()
 W['reviews']['flag:'+row['name']]={'fingerprint':slug([x['url'],path.as_posix(),blob]),'status':'upstream-terms','source':m['source'],'evidence':m['license'],'reviewed_on':'2026-12-14','note':m['note']}
assert len(by)==809 and sum('/OfficialCoasts/' in x['url'] for x in by.values())==len(maps)==5
write('Flags.json',F);write(A/'Regional-Sources.json',R);write('artwork-review.json',W)
p=Path('README.md'); txt=p.read_text(); token='**地理数据署名：**'
i=txt.index('\n',txt.index(token))
txt=txt[:i].rstrip('。')+f' · [官方岛屿轮廓来源]({D.as_posix()}/ATTRIBUTION.md) · 法罗群岛：The Faroese Environment Agency, Umhvørvisstovan。'+txt[i:]
p.write_text(txt)
