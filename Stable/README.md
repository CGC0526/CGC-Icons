# 常用策略组：跟随最新版

[Index.json](Index.json) 是稳定图片地址清单，不是第四套应用导入包。客户端的 `icon-url` 可以使用 `url` 字段。地址统一为 `https://raw.githubusercontent.com/CGC0526/CGC-Icons/main/Stable/Icons/<id>.png`，标识使用小写 ASCII 与短横线，旗帜使用 `flag-<地区代码>`。中文名或原始文件位置变更不会影响稳定地址。

- **跟随新版：** 用 `url`。仓库更新同一稳定文件后，客户端刷新图标即可读取新版；若有缓存，可能要重新加载配置。
- **保持现状：** 用 `pinned_url`，它指向此次同步的精确版本。历史固定版本不删除。
- **留意历史外观：** 个别链接有意指向兼容图，例如旧 Qure 图标或旗面，并非图册同名默认图。两者若不同，以清单中的固定来源为准。

首批 64 个稳定地址与其固定来源逐字节相同。之后更新图时，同时更新列表的固定来源及 Git blob 摘要。

## 公开链接承诺与巡检

- **日常导入：** `main/Apps.json`、`main/VPN.json`、`main/Flags.json` 是公开目录，条目可更新。别把内部清单或旧存档当成新的导入入口。
- **长期单图：** `main/Stable/Icons/<id>.png` 保留已发布的路径和 ID。同地址的 PNG 可以精修或回退；要锁定图像版本，用 [Stable/Index.json](Index.json) 的 `pinned_url`。历史固定链接继续保留，但不是跟随新版的入口。
- **必要变更：** 能保留旧路径就保留。确实不能继续服务时，在[更新日志](../CHANGELOG.md)说明受影响路径、原因、替代地址和迁移方法；遇安全或权利方面的紧急请求先处理，再在不泄露隐私的前提下说明。
- **联网巡检：** [GitHub Actions](https://github.com/CGC0526/CGC-Icons/actions/workflows/validate-icons.yml)计划每周二北京时间 11:17 执行，也可手动触发。会读取四份公开 Raw 索引并核查发布的 PNG 与稳定图的固定版本。调度可能延迟，普通 PR/推送的代码检查不是联网结果；也不保证外部网络或客户端缓存的刷新时间。
- **故障反馈：** 只提供客户端版本和公开链接，勿提交私人配置。见[使用示例](../docs/PUBLIC-EXAMPLES.md)与[反馈模板](https://github.com/CGC0526/CGC-Icons/issues/new/choose)。
