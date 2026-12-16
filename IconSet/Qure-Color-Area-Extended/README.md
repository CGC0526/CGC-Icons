# CGC 地区图标

旗帜现用目录按地区只提供一款。能确认是 Qure 原作的图标直接保留上游原 PNG（144 × 144），不放大、不重调；其他地区使用 Q 风格旗帜（288 × 288）。新版从可核实的旗帜资料取旗形和图案，仅加克制的纵向明暗和圆角，不把渐变版标为官方原图。没有确切数字色值的条目区分数字资料取样、印染色标准与参考色；尚待进一步验证的既有 Q 风格旗面继续可用，不用未验图片替代。

共 269 个旗帜地区条目（23 枚 [Koolson / Qure Color (Area)](https://github.com/Koolson/Qure) 原作，246 个扩展条目）。这不计地图或缩写；地区索引用于辨识，含部分组织或旧地区用旗，不代表每个地区有独立官方旗帜。历史平涂版、旧 PNG 和固定地址保留为兼容用途，不在现用列表重复出现。

- [Loon 一键导入](https://www.nsloon.com/openloon/import?iconset=https%3A%2F%2Fraw.githubusercontent.com%2FCGC0526%2FCGC-Icons%2Fmain%2FFlags.json)
- [Flags.json 原始地址](https://raw.githubusercontent.com/CGC0526/CGC-Icons/main/Flags.json)
- [逐图出处与处理方式](../../docs/rights/flags.csv) · [覆盖和图源清单](coverage.json)


[地区组图标设计与验收规范](DESIGN-STANDARD.md)统一说明现用选版、旗面尺寸、四角及边框、旗面光影、缩写和地图。既有扩展底图来自 [lipis / flag-icons](https://github.com/lipis/flag-icons/tree/4612960fd030e9e37648ec0f0cd19a663e27831e/flags/4x3)，相应文件保留 [MIT 许可](LICENSE-flag-icons)。具体使用的官方或其他核实图样见逐图出处。

导入地址统一为仓库根目录的 `Flags.json`。子目录旧索引已停用。PNG 链接固定到当前已验证的素材提交，避免客户端复用旧文件；今后更新旗面时只需更新这一份索引。


## 地区缩写与地图轮廓

`Flags.json` 按「旗帜 → 缩写 → 地图」同组排列，涵盖 **269 枚旗帜、269 枚缩写和 268 枚地图**。原应用库中的同类条目已归入本库。旧 PNG 和固定地址继续供历史配置使用。

地图以 Qure 轮廓和逐图核实的地理资料为依据，主要使用固定版本的 [Natural Earth 1:10m](https://www.naturalearthdata.com/downloads/10m-cultural-vectors/)，数据采用[公共领域条款](https://www.naturalearthdata.com/about/terms-of-use/)。图标不按统一地图比例尺绘制，仅供地区辨识；轮廓采用图源的制图口径，不表示对边界或主权立场的认可。

[地图覆盖说明](Map-Coverage.json) · [主色核对](Regional-Colors.json) · [缩写与地图来源](Regional-Sources.json)

[打开地区图库](https://cgc-icon-catalog.pristinegenet1.chatgpt.site/#collection=flags)。地区卡共享中文名、英文名、缩写和其他别名；检索资料独立于 `Flags.json`，不改变客户端导入名称。客户端是否使用图库别名取决于客户端，查询可先在图库完成。

`coverage.json` 是扩展底稿覆盖记录，逐枚当前出处以 `docs/rights/flags.csv` 为准。新增、移除或更名地区条目时，先刷新 `docs/catalog.json`，再运行 `node scripts/build_regional_gallery.mjs docs/catalog.json > docs/regional-gallery.json` 并提交两份图库数据。未改图时不新增图源核验记录。

从仓库根目录生成对照页（不修改索引或图片）：

```sh
python3 scripts/regional_preview.py --base-ref main --output /tmp/cgc-region-preview.html
python3 scripts/regional_preview.py --name 'Aland Islands · 地图.png' --output /tmp/cgc-region-preview.html
```

预览从固定图片地址读取图片。本地离线时仅能生成页面，不能据此视为图片验收通过。
