from pathlib import Path
from hashlib import sha256
import json
from subprocess import check_output
from scripts.check_artwork_changes import slug
from urllib.parse import unquote,urlsplit
src_root=Path('IconSet/Qure-Color-Area-Extended')
sha=check_output(['git','rev-parse','HEAD'],text=True).strip()
raw='https://raw.githubusercontent.com/CGC0526/CGC-Icons/'
O='https://www.openstreetmap.org/'
G='https://catalogue.data.wa.gov.au/en/dataset/cocos-coast-outline-2011'
W='https://www.linz.govt.nz/products-services/maps/antarctic-pacific-and-nz-offshore-islands-maps/pacific-region-maps'
F='https://ifrecor.fr/wp-content/uploads/2022/04/eds-2020-clipperton.pdf'
ref={
 'CP':(O+'way/160415456/history','OSM 外海岸 way 160415456 v47、潟湖 relation 5883538 v5；以 IFRECOR 2020 水深图核对。','保留不规则环礁外缘、中央潟湖与较大的湖中小岛；透明画布。',[F,O+'relation/5883538/history'],['119 段海岸线','1 个主要潟湖'],57,[29,35,259,252]),
 'TK':(O+'relation/8548080/history','OSM reef relations 8548080 v3 / 8548063 v7 / 8548079 v5 及三环礁的当期 OSM 海岸；以 LINZ PI01–PI03（1:25,000，2014）核对。','Atafu、Nukunonu、Fakaofo 三座环礁分别按真实形状与正北方向等比排入一枚图标，不表达岛间距离。较大的潟湖留透明。亮蓝表示可见陆地；较浅半透明蓝表示部分有源图依据的浅礁。',[W,O+'relation/8548063/history',O+'relation/8548079/history'],['Atafu','Nukunonu','Fakaofo'],29,[23,18,254,270]),
 'CC':(G,'Cocos Coast Outline 2011；北基林海岸 OSM way 91646325 v17、内潟湖 way 168435948 v5。','南环礁采用 Geoscience Australia 2011 海岸多部件；北基林用更细的海岸和潟湖。南、北放入独立比例的分图，保留陆地间水道，不代表真实岛间距离。',[O+'way/91646325/history',O+'way/168435948/history','https://australianmarineparks.gov.au/parks/indian-ocean-territories-marine-parks/indian-ocean-territories-maps/'],['North Keeling','South Keeling'],66,[39,22,264,265])
}
def read(p):return json.loads(Path(p).read_text())
def write(p,d):Path(p).write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
flags=read('Flags.json');source=read(src_root/'Regional-Sources.json');review=read('artwork-review.json')
lookup={x['name']:x for x in flags['icons']}
for row in source['icons']:
 code=row.get('region_code')
 if code not in ref:continue
 src,ver,note,refs,items,_,bounds=ref[code]
 path=src_root/'Regional'/'QureDetail'/f'shape-{code.lower()}.png'
 if not path.exists():raise ValueError(path)
 x=lookup[row['name']]; pre=x['url']; prev=row['source']
 x['url']=raw+sha+'/'+path.as_posix()
 credit='© OpenStreetMap contributors'
 if code=='CC':credit+='；Geoscience Australia / Cocos Coast Outline 2011 (CC BY 4.0)'
 row.update(path=path.as_posix(),source=src,source_asset=refs[-1] if code=='CC' else refs[1] if code=='TK' else refs[-1],source_version=ver,treatment=note,artwork_credit=credit,previous_detail_image=pre,previous_geometry_source=prev,detail_references=refs,detail_features=items,island_inset=code!='CP',optical_fit={'visible_bounds':bounds})
 for old in ('source_features','source_collection','silhouette_pixels_32'):row.pop(old,None)
 blob=check_output(['git','hash-object',path.as_posix()],text=True).strip()
 review['reviews']['flag:'+row['name']]={'fingerprint':slug([x['url'],path.as_posix(),blob]),'status':'upstream-terms','source':src,'evidence':'https://www.openstreetmap.org/copyright' if code!='CC' else 'https://creativecommons.org/licenses/by/4.0/','reviewed_on':'2026-12-14','note':note}
assert len(lookup)==809 and sum('/QureDetail/' in x['url'] for x in lookup.values())==3
write('Flags.json',flags);write(src_root/'Regional-Sources.json',source);write('artwork-review.json',review)

notice='IconSet/Qure-Color-Area-Extended/Regional/QureDetail/ATTRIBUTION.md'
for file,anchor,line in [('授权范围.md','## 署名及其他权利',f'- [环礁地图地理资料署名]({notice})：本库制作的成品与原始地理数据库是不同作品；上游地理数据保留各自许可，不由本项目重新许可。'),('README.md','**图标出处：**',f'**地理数据署名：** [环礁地图来源]({notice})。')]:
 p=Path(file)
 text=p.read_text()
 if line not in text:
  i=text.index(anchor)
  j=text.index('\n',i)
  text=text[:j]+('\n\n' if file=='README.md' else '\n')+line+text[j:]
  p.write_text(text)
