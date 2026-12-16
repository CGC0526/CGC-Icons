# 反馈和贡献

- 在 [Issue 模板](https://github.com/CGC0526/CGC-Icons/issues/new/choose)选择「图标或导入问题」「图源或授权订正」或「公开使用案例」。一次反馈一枚图标或一个可复现的问题。
- 提供客户端、版本、公开 URL、预期和实际现象即可。截图先裁掉账户和节点；**不要上传配置文件、订阅链接、令牌、私人截图或登录信息。**
- 新增或换图时必须附与提交图片版本对应的来源或授权依据。没有授权依据就写可核实的来源；公开条目使用统一来源字段，不另加许可状态标记；不要将另一个收录库的链接当成授权。App Store 和 TestFlight 也可作为来源；对应版本须有公开分发范围的依据。
- 图像外观建议可附深浅底预览；稳定链接不能因改名、分类、重绘而删除。参见[稳定链接承诺](Stable/README.md#公开链接承诺与巡检)。
- 维护代码或图标请先看[应用图标规范](IconSet/Qure-Color-Apps/DESIGN-STANDARD.md)、[地区组图标规范](IconSet/Qure-Color-Area-Extended/DESIGN-STANDARD.md)、[快速入门](docs/TOOLS-QUICKSTART.md)、[维护流程](MAINTENANCE.md)和[逐图登记](docs/rights/README.md)。

- 新增款先分配永久 `icon_id`；修图、改名与移动分类时保留该 ID。默认导入链接与历史固定图不随改名迁移。
- 地区新款在 `catalog-policy.json` 的 `regional_assets_by_id` 登记；同款换 PNG 路径时保留原 ID。三份客户端导入文件的结构不变。
- 同一目标的图标变更合成一批、一个 PR；先在本地用统一入口验收，再开 PR。新增素材先验证固定图能公开读取，之后才更新客户端目录。见[一次发布、一个 PR](MAINTENANCE.md#一次发布一个-pr)。
