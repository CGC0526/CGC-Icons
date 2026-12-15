# CGC 图标资源引擎

## 从同一份发布数据构建

应用主清单、地区登记和 Stable 仍按 [原发布流程](../MAINTENANCE.md) 维护。图册的永久 ID 将三套客户端视图连接到一个只读资源表。VPN 复用应用 ID，Stable 使用独立命名空间。只有文件字节完全相同的资源才共享存储。同一旗面可以代表不同地区，不能合并地区身份。

使用仓库指定的 Python 和 requirements-release.txt。轻量验证无需联网，完整构建需要完整克隆，包括保留历史素材的分支。若缺少提交，先从可信远端补齐。

```sh
git fetch origin '+refs/heads/*:refs/remotes/origin/*'
PYTHONPATH=scripts python -B -m cgc
PYTHONPATH=scripts python -B -m cgc --output ../cgc-release
```

输出目录必须尚不存在且位于仓库外。构建在同一文件系统临时目录中完成，成功后才发布。可重建的文件无需提交。

- 打开 index.html 浏览全部校样、同图不同身份、相似候选、固定图与工作树差异。点击校样打开原图。
- registry.json 和 registry.db 提供相同记录。SQLite 表 icons 包含 id、name、sha256、metadata，metadata 为 JSON。
- objects 以完整 SHA-256 为文件名保存原始字节。proof 保存浅深底配对样张。manifest.json 记录除自身以外每个产物的校验值。
- flag.json、code.json、map.json 为可选地区分包，保留固定 URL。现用客户端继续使用根目录三个入口。

## 解读测量

light32、dark32 等字段依次表示线性 RGB 与背景差异的平均幅值、横向与纵向加权中心偏移（相对画布尺寸）、边缘变化。各尺度平均幅值小于 0.018 或偏移超过 12% 时提示复核。阈值用于筛查；复杂轮廓、群岛和刻意不对称的标志可能被标记。相似候选采用浅底 32 px 缩略图的 64 位差分哈希，距离不超过 3，排除同尺寸同像素项。不能据此自动重画或删除。

每次构建都从固定提交读图，禁止用同路径现行文件替代。Stable 额外校验本地字节。跨版本比较时按永久 ID 对照两份 registry.json 中的 sha256。

## 原图保护与回退

scripts/cgc/protected.json 锁定初始 2,555 个目录身份与 64 个稳定身份的固定链接、跟随链接和所属集合。普通单元测试会阻断丢失身份、改绑和移出集合。带基准的发布预检还会阻断所有既有 PNG 的覆盖、删除和移动，包括未上架的历史素材。

未经所有者逐项同意，不修改原图或锁。获准换图时优先在新路径追加原料，提供旧、新样张及差异，仅更新已获准条目的指纹并走原有审核。新增永久身份在发布时追加保护记录。不能通过全量刷新锁来消除告警。回退时恢复之前的生成器和相应索引，保留已公开素材提交。

## 图册工作台

自选清单只保存公开固定地址。匹配器读取 [Proxy Group] 和 [Policy Group] 段的等号左侧名称，忽略节点和参数。不会改写配置。复制的 icon-url 参数适用于 Surge，Loon 可用自选 JSON。文件最大 4 MB，最多 500 个分组。页面没有图标时检查目录加载，勿把空结果导作替代订阅。

## 工作台验收

自选后展开「并排比较」，支持 16、24、32、48、64 CSS 像素浅深底对照。下载分包按地区类型或应用透明款标签筛选，独立于自选清单。透明款指目录标记的版本，不代表所有带 Alpha 通道的 PNG。

可选的浏览器回归测试需要 Playwright 和 Chromium。先在仓库根目录运行 `python -m http.server 8844 --bind 127.0.0.1`，再在另一终端运行 `python scripts/check_studio_browser.py`。可用 CGC_BROWSER 指向 Chromium。测试使用合成分组并阻断外部 HTTPS，验证本地交互和导出，不检查公网图像显示。
