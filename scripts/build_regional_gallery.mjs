// Run with Node.js: node scripts/build_regional_gallery.mjs docs/catalog.json > docs/regional-gallery.json
// Main bilingual names: Unicode CLDR as provided by Intl.DisplayNames. Local names below are search aliases.
import fs from 'node:fs';
const flags = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')).collections.flags;
const zhNames = new Intl.DisplayNames(['zh-Hans'], {type:'region',fallback:'none'});
const enNames = new Intl.DisplayNames(['en'], {type:'region',fallback:'none'});
const custom = {
  'sh-ac':['阿森松岛'],asean:['东南亚国家联盟','东盟'],'es-pv':['巴斯克自治区','Euskadi'],'es-ct':['加泰罗尼亚','Catalunya'],cefta:['中欧自由贸易协定'],eac:['东非共同体'],'gb-eng':['英格兰'],'es-ga':['加利西亚','Galicia'],arab:['阿拉伯国家联盟','阿盟'],'gb-nir':['北爱尔兰'],pc:['太平洋共同体'],'sh-hl':['圣赫勒拿岛'],'gb-sct':['苏格兰','Alba'],'sh-ta':['特里斯坦-达库尼亚群岛'],'gb-wls':['威尔士','Cymru'],
  'qure-la':['Qure 缩写旧版','历史 LA','Qure LA'],
  'world':['世界','World'],asia:['亚洲','Asia'],europe:['欧洲','Europe'],africa:['非洲','Africa'],americas:['美洲','Americas'],'latin-america':['拉丁美洲','Latin America','América Latina'],oceania:['大洋洲','Oceania'],
  ax:['奥兰群岛','奥兰','Åland','Aland','Åland Islands'],gb:['英国','UK','Great Britain'],us:['美国','USA','United States of America'],cn:['中国','中华人民共和国'],la:['老挝','ລາວ','Lao PDR'],cz:['捷克','Česko','Czech Republic'],de:['德国','Deutschland'],fi:['芬兰','Suomi'],fr:['法国'],'is':['冰岛','Ísland'],tr:['土耳其','Türkiye'],ci:['科特迪瓦','Côte d’Ivoire','Ivory Coast'],cv:['佛得角','Cabo Verde'],st:['圣多美和普林西比','São Tomé e Príncipe'],cw:['库拉索','Curaçao'],bl:['圣巴泰勒米','Saint-Barthélemy'],re:['留尼汪','La Réunion'],es:['西班牙','España'],jp:['日本','にほん'],kr:['韩国','대한민국'],gr:['希腊','Ελλάδα'],ch:['瑞士','Schweiz','Suisse','Svizzera'],at:['奥地利','Österreich'],br:['巴西','Brasil'],pt:['葡萄牙'],mx:['墨西哥','México'],pe:['秘鲁','Perú'],pa:['巴拿马','Panamá'],co:['哥伦比亚'],vn:['越南','Việt Nam'],kp:['朝鲜','조선'],bt:['不丹','འབྲུག་ཡུལ'],np:['尼泊尔','नेपाल'],in:['印度','भारत'],bh:['巴林','البحرين'],bm:['百慕大'],en:['英格兰']
};
const names = {cn:'China',us:'United States',gb:'United Kingdom','qure-la':'Qure legacy LA',world:'World',asia:'Asia',europe:'Europe',africa:'Africa',americas:'Americas','latin-america':'Latin America',oceania:'Oceania'};
const mapKeys = {'china':'cn','united-states':'us'};
const scopes = {'flag-map-united-states':'美国相连本土 48 州，不含阿拉斯加和夏威夷。','flag-map-world':'Qure 世界示意图，未画南极洲。','flag-map-europe':'Qure 欧洲示意图，未画冰岛。','flag-code-qure-la':'Qure 历史缩写款，不代表老挝。'};
const organizational = new Set(['arab','asean','cefta','eac','eu','pc','un']);
const byId = {}, byName = {}, regions = {};
for (const [name,,,,style,,aliases,id] of flags) {
  const map = id.startsWith('flag-map-');
  const suffix = id.replace(/^flag-(?:qure-original-|code-|shape-|map-)?/,'');
  const regionKey = map ? mapKeys[suffix] || suffix : suffix;
  const code = map && !mapKeys[suffix] || regionKey === 'qure-la' ? '' : regionKey.toUpperCase();
  const label = name.replace(/\.png$/i,'').split(' · ')[0].replaceAll('_',' ');
  const local = custom[regionKey] || [];
  const en = names[regionKey] || (code.length === 2 ? enNames.of(code) : '') || label;
  const zh = local[0] || (code.length === 2 ? zhNames.of(code) : '') || en;
  const region = regions[regionKey] ||= {code,zh,en,aliases:[]};
  region.aliases = [...new Set([...region.aliases, ...local, label, ...aliases || []].filter(Boolean))];
  const kind=style==='regional-code'?'code':style?.startsWith('regional-map')?'map':'flag';
  const badge = style==='qure-flag-original' || map && style==='regional-map' ? 'Qure 原图' : style==='qure-style-flag'?'Q 风格重制':undefined;
  if (Object.hasOwn(byId,id)) throw Error('Repeated icon ID: '+id);
  if (Object.hasOwn(byName,name)) throw Error('Repeated public name: '+name);
  byName[name] = id;
  const status = kind==='flag' && organizational.has(regionKey) ? '组织旗帜' : regionKey==='qure-la' ? '历史图样' : undefined;
  byId[id] = {regionKey,kind,...badge&&{badge},...status&&{status},...scopes[id]&&{scope:scopes[id]}};
}
console.log(JSON.stringify({version:1,byId,byName,regions}));

