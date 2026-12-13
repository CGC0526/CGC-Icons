# 逐图来源与许可登记

这是证据状态表，不是整库授权书。代码 MIT 不延伸到图标、图片、商标或图集数据。这些条目从仓库当前来源清单和索引核对生成，未逐项向权利人取得新许可。

| 状态 | 如何理解 |
| --- | --- |
| 上游条款已核对 | 有固定版底图和对应上游条款。包含 flag-icons 底图与另有准确条款的单独素材，保留各自署名与声明。这不替代适用的旗帜、标志用途限制。 |
| 仅确认来源 | 有公开图源或追溯证据，但未核定当前成图是否可按指定用途再分发。官方来源、重绘和署名都不等于授权。 |
| 待核实 | 缺少可核对的公开图源，或仅有截图、原创标注、旧档案线索。不要把这类条目当成可再授权素材。 |

- **应用与 VPN：** [01](apps-01.csv) · [02](apps-02.csv) · [03](apps-03.csv) · [04](apps-04.csv) · [05](apps-05.csv) · [06](apps-06.csv) · [07](apps-07.csv)。VPN 是应用的子集，表内标注，不重复登记。
- **其他：** [地区旗帜](flags.csv) · [稳定单图](stable.csv) · [兼容存档与未入索引图像](archive.csv)。
- 表中的路径用于定位。应用和旗帜若使用带提交号的链接，以导入 JSON 的固定版本为准，不用主分支同名文件推断字节相同。原始作者条款及各素材的固定来源才是依据。

## 更新登记

新增或替换图标时，在来源清单中登记准确出处和版本。对于截图、重建或原创图，写明必要线索，不上载私人原图，不凭名称猜许可。提升某条素材的状态时，附上游文件、固定提交、许可原文和适用范围。保持原有发布历史不变。

新增的图像先加入 Git 暂存区，再运行 `python3 scripts/build_rights_register.py`。生成的 CSV 和来源清单应一起提交，勿手改表格；CI 只校验它与来源、索引及图像清单是否一致，不判定著作权。

### 几类已核对的上游条款线索

- [Simple Icons 声明](https://github.com/simple-icons/simple-icons/blob/develop/DISCLAIMER.md)不保证所有品牌图都适用 CC0。[GIMP 官方标志条款](https://www.gimp.org/about/linking.html)仍需对照具体版本、署名及相同方式共享等要求；豆瓣素材须看[其公开权利说明](https://www.douban.com/about/legal#info_data)。
- [Dashboard Icons](https://raw.githubusercontent.com/homarr-labs/dashboard-icons/a3b1928ca23eb004d33577c7473474aeb0d58bef/LICENSE)、[Lobe Icons](https://raw.githubusercontent.com/lobehub/lobe-icons/5034719d101444e1e5931831bdc1a858c9111f8a/LICENSE)、[Tabler](https://raw.githubusercontent.com/tabler/tabler-icons/61253b1946364dd4bb187b423eb43ff5b52ed8fd/LICENSE)、[Devicon](https://raw.githubusercontent.com/devicons/devicon/32fe1d3b3f36ad11f90ab94f7db59738139c2bf6/LICENSE)的集合许可不自动覆盖第三方品牌权利。
- [theSVG 条款](https://github.com/glincker/thesvg/blob/main/LEGAL.md)区分其自有 UI 图标和品牌图标，不把品牌目录统一视作 MIT。
- 精确历史图源记录保存在 [archived-source-evidence.json](../../archived-source-evidence.json)。记录跟随文件字节，不凭相同图标名来套用来源。

### 历史存档复核

结合旧版来源清单和固定提交，给 213 个存档文件补到与现有文件字节一致的历史出处。这些条目只标「仅确认来源」，不推定再分发授权。另有 23 个未列入导入索引的存档仍缺此类证据，涵盖矢量母版、图册预览和少数单图；不因此删减文件。另有 28 个兼容副本与各自固定的上游版本逐字节核对一致，仍按第三方来源处理。

本次新增素材的逐项出处、使用条款与待核范围见[五类扩展图源](../../FIVE-CATEGORY-SOURCES.md)。待核不等于有许可，仅在仓库所有者明确允许先行收录的批次使用，不继承为默认许可。已明确不允许此用法的素材不纳入。
