# CGC 地区旗帜 · Qure Color

共 270 张旗帜：保留 [Koolson / Qure Color (Area)](https://github.com/Koolson/Qure) 原有的 23 个地区旗面（23 张均为独立高清重绘），并新增 247 张同风格旗帜。图标集不包含地图、占位图或字母徽标。旧 Dashboard 图标集及其自动生成流程已退役。

- [Loon 一键导入](https://www.nsloon.com/openloon/import?iconset=https%3A%2F%2Fraw.githubusercontent.com%2FCGC0526%2FCGC-Icons%2Fmain%2FFlags.json)
- [Flags.json 原始地址](https://raw.githubusercontent.com/CGC0526/CGC-Icons/main/Flags.json)，也可复制到支持同格式的客户端
- [270 张旗帜预览](Preview.jpg) · [新增旗帜覆盖清单](coverage.json)

原有 23 个旗面都已精修。浅色旗面补了细边界；埃及的金鹰保留双翼与胸盾，以便小尺寸辨认。泰国旗修正了条纹间的细透明缝。原图对应关系见 [refined-originals.json](refined-originals.json)。

新增部分包含 228 个 ISO 3166-1 地区条目和 19 个额外地区或组织条目。合计覆盖全部 249 个 ISO 3166-1 条目；部分地区沿用同一面旗。ISO 或地区代码用于图标索引；某些图案是来源项目采用的地区表示，不均为独立的官方旗帜。

当前 270 张旗面均为 288 × 288 透明 PNG；原有旗面重新用矢量绘制，不放大原始位图。图案保留 Qure 的圆角、留白、渐变和小尺寸化简，不是 Qure 官方发布。圆角外轮廓以原版旗面校准；同色旗面的深浅与渐变重新校色，部分细徽章做了局部清晰度调整。尼泊尔保留非矩形旗形。不是 Qure 官方扩展，复杂徽章细节保留各自图案。新增底图来自 [lipis / flag-icons](https://github.com/lipis/flag-icons/tree/4612960fd030e9e37648ec0f0cd19a663e27831e/flags/4x3)，适用附带的 [MIT 许可](LICENSE-flag-icons)。

导入地址统一为仓库根目录的 `Flags.json`。子目录旧索引已停用。PNG 链接固定到当前已验证的素材提交，避免客户端复用旧文件；今后更新旗面时只需更新这一份索引。


## 地区缩写与地图轮廓

`Flags.json` 包含原有 270 枚旗帜、对应的 270 枚地区缩写、1 枚 Qure 补充缩写和原有 9 枚 Qure 轮廓款，以及按旗帜配色制作的新地图款。旗帜原图及其旧地址不变。原应用库中的同类缩写和地图归入本库；原 PNG 及其固定地址保留。

缩写款保留 Qure 示意的彩色圆角底板和居中白字。已有 Qure 版本原样等比转换到本库 288 px 画布；补齐款按对应旗帜的主色调单独绘制，并兼顾深浅背景与小尺寸。英国缩写图保留 Qure 的 UK 写法，同时可用 GB 检索；Qure 的 LA 旧款不替代按老挝旗帜绘制的 LA。短标签不改变所对应的地区代码。

[逐图出处](../../docs/rights/README.md) · [缩写与地图的来源记录](Regional-Sources.json)


### 同地区三款同组

导入表按原旗帜顺序，把「旗帜 → 缩写 → 地图」放在一起。已有图标的固定链接不变；中国、美国的 Qure 轮廓仍作为同地区备选，洲级及世界轮廓另列。国际组织旗帜不硬配行政轮廓，未配地图的条目见[覆盖说明](Map-Coverage.json)。

新图沿用统一的 288 px 画布、圆角板与边距，由对应旗帜提取主色并调整对比度。地图取自固定版本的 [Natural Earth 1:10m](https://www.naturalearthdata.com/downloads/10m-cultural-vectors/)，其数据采用[公共领域条款](https://www.naturalearthdata.com/about/terms-of-use/)。轮廓保持等比，按视觉面积和小尺寸辨识度微调；稀疏岛群有时使用分图，具体逐图注明。图标不按统一地图比例尺绘制，仅供地区辨识；轮廓采用图源的制图口径，不表示对边界或主权立场的认可。

### 主色终审

[主色核对表](Regional-Colors.json)逐一对应当前旗面与同组图标。多色旗从旗面实际色彩中选择适合识别、与白色主体对比足够的主色，不将色条混成模糊的平均色；白底旗使用有代表性的图形或色带作为辅色。香港、日本保留截图参考款的原红。只改需要校正的款，旗帜原图、图案大小、地图轮廓、透明边缘和原固定链接不动。
