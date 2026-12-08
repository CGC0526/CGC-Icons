# CGC Icons

个人维护的 Surge / Loon 应用、策略组及地区图标库。可以按名称找图并复制单图地址，也可以导入整套。

<!-- overview:start -->
## 三套图标库

| 图标库 | 数量 | 详情 / 预览 | 导入 |
| --- | ---: | --- | --- |
| 应用与策略组 | 1,698 | [查看](Apps-Categories.md) | [JSON 地址](https://raw.githubusercontent.com/CGC0526/CGC-Icons/main/Apps.json) · [Loon 一键导入](https://www.nsloon.com/openloon/import?iconset=https%3A%2F%2Fraw.githubusercontent.com%2FCGC0526%2FCGC-Icons%2Fmain%2FApps.json) |
| VPN 专库 | 83 | [查看](IconSet/Qure-Color-Apps/README.md#vpn-与网络代理) | [JSON 地址](https://raw.githubusercontent.com/CGC0526/CGC-Icons/main/VPN.json) · [Loon 一键导入](https://www.nsloon.com/openloon/import?iconset=https%3A%2F%2Fraw.githubusercontent.com%2FCGC0526%2FCGC-Icons%2Fmain%2FVPN.json) |
| 地区旗帜 | 270 | [查看](IconSet/Qure-Color-Area-Extended/Preview.jpg) | [JSON 地址](https://raw.githubusercontent.com/CGC0526/CGC-Icons/main/Flags.json) · [Loon 一键导入](https://www.nsloon.com/openloon/import?iconset=https%3A%2F%2Fraw.githubusercontent.com%2FCGC0526%2FCGC-Icons%2Fmain%2FFlags.json) |

应用库共 **29 类**。另有 **64 个**可选的稳定单图地址。VPN 专库是应用库的精选子集，不计入总数两次。
<!-- overview:end -->

## 从哪里开始

- **找一枚图标：** [搜索图册源码与下载](docs/index.html) · [分类目录](Apps-Categories.md)。可按中英文、简称和类别检索，切换深浅背景、对照变体并复制单图链接。
- **导入整套：** 将表中的 JSON 地址添加到客户端的图标库。Loon 可以点一键导入；Surge 在对应策略组的图标选择器中添加索引，再选择图标。
- **让常用策略组图标跟随更新：** [查阅稳定地址索引](Stable/Index.json) · [使用说明](Stable/README.md)。这是可选入口，并不会覆盖原有导入索引。
- **查来源或变更：** [素材与授权说明](ATTRIBUTION.md) · [更新日志](CHANGELOG.md) · [维护与发布说明](MAINTENANCE.md)。

## 链接怎么选

| 想做什么 | 该用哪个地址 |
| --- | --- |
| 浏览整套、看到新条目 | 三套固定的 JSON 导入链接 |
| 选定一个图标，保持这版外观 | 带提交号的单图固定版本链接 |
| 同一个策略组自动跟随以后精修 | 可选的 `main/Stable/Icons/…` 链接；客户端缓存可能要刷新 |

过去的固定版本和历史兼容地址保留。透明无底版与仅四角透明的圆角原版是两回事。

应用按品牌或用途分区，常见款优先，相关变体并排。VPN 专库聚焦 VPN 与代理客户端；地区旗帜库不收地图、字母牌或趣味符号。应用库内仍可找到这些策略图标。

[应用设计标准](IconSet/Qure-Color-Apps/DESIGN-STANDARD.md) · [旗帜范围及来源](IconSet/Qure-Color-Area-Extended/README.md)

## 引用仓库与致谢

以下仓库为图标的素材出处或品牌核验参考，感谢各项目及原作者。

- **图标集与设计素材：** [Koolson/Qure](https://github.com/Koolson/Qure)、[Orz-3/mini](https://github.com/Orz-3/mini)、[lipis/flag-icons](https://github.com/lipis/flag-icons)、[simple-icons/simple-icons](https://github.com/simple-icons/simple-icons)、[homarr-labs/dashboard-icons](https://github.com/homarr-labs/dashboard-icons)、[lobehub/lobe-icons](https://github.com/lobehub/lobe-icons)、[devicons/devicon](https://github.com/devicons/devicon)、[tabler/tabler-icons](https://github.com/tabler/tabler-icons)、[sooyaaabo/IconLibrary](https://github.com/sooyaaabo/IconLibrary)、[zagnut531/macOS-26-Icons](https://github.com/zagnut531/macOS-26-Icons)、[ljmng7/macOS27-system-icons](https://github.com/ljmng7/macOS27-system-icons)、[DocSystem/bigsur-icons-for-catalina](https://github.com/DocSystem/bigsur-icons-for-catalina)、[shindgew/WHATSINStash](https://github.com/shindgew/WHATSINStash)；另有 [theSVG](https://thesvg.org/) 素材。

<details>
<summary>查看应用、品牌和 VPN 客户端的来源仓库</summary>

- **应用与品牌图源或核验参考：** [TelegramMessenger/Telegram-iOS](https://github.com/TelegramMessenger/Telegram-iOS)、[mastodon/mastodon](https://github.com/mastodon/mastodon)、[momentum-design/momentum-ui](https://github.com/momentum-design/momentum-ui)、[ankitects/anki](https://github.com/ankitects/anki)、[obsproject/obs-studio](https://github.com/obsproject/obs-studio)、[jgraph/drawio](https://github.com/jgraph/drawio)、[jitsi/jitsi-meet](https://github.com/jitsi/jitsi-meet)、[photopea/photopea](https://github.com/photopea/photopea)、[mpv-player/mpv](https://github.com/mpv-player/mpv)、[Stremio/stremio-brand](https://github.com/Stremio/stremio-brand)、[seerr-team/seerr](https://github.com/seerr-team/seerr)。
- **VPN 与代理客户端图源：** [2dust/v2rayN](https://github.com/2dust/v2rayN)、[2dust/v2rayNG](https://github.com/2dust/v2rayNG)、[AirVPN/Eddie](https://github.com/AirVPN/Eddie)、[chen08209/FlClash](https://github.com/chen08209/FlClash)、[clash-verge-rev/clash-verge-rev](https://github.com/clash-verge-rev/clash-verge-rev)、[GUI-for-Cores/GUI.for.Clash](https://github.com/GUI-for-Cores/GUI.for.Clash)、[KaringX/clashmi](https://github.com/KaringX/clashmi)、[libnyanpasu/clash-nyanpasu](https://github.com/libnyanpasu/clash-nyanpasu)、[MatsuriDayo/NekoBoxForAndroid](https://github.com/MatsuriDayo/NekoBoxForAndroid)、[MetaCubeX/ClashMetaForAndroid](https://github.com/MetaCubeX/ClashMetaForAndroid)、[MetaCubeX/ClashX.Meta](https://github.com/MetaCubeX/ClashX.Meta)、[mihomo-party-org/clash-party](https://github.com/mihomo-party-org/clash-party)、[mullvad/mullvadvpn-app](https://github.com/mullvad/mullvadvpn-app)、[shadowsocks/shadowsocks-android](https://github.com/shadowsocks/shadowsocks-android)、[shadowsocks/shadowsocks-windows](https://github.com/shadowsocks/shadowsocks-windows)、[shadowsocks/ShadowsocksX-NG](https://github.com/shadowsocks/ShadowsocksX-NG)、[Tunnelblick/Tunnelblick](https://github.com/Tunnelblick/Tunnelblick)、[xchacha20-poly1305/husi](https://github.com/xchacha20-poly1305/husi)。

</details>

[逐图出处](IconSet/Qure-Color-Apps/Sources.json) · [旗帜出处](IconSet/Qure-Color-Area-Extended/README.md) · [稳定图标出处](Stable/Provenance.json) · [素材与授权说明](ATTRIBUTION.md)。署名不代表获准再分发，也不代表原项目背书；各素材与商标仍归相应权利人。
