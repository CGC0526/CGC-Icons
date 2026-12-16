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

scripts/cgc/protected.json 锁定现用目录身份与 64 个稳定身份的固定链接、跟随链接和所属集合。普通单元测试会阻断丢失身份、改绑和移出集合。带基准的发布预检还会阻断所有既有 PNG 的覆盖、删除和移动，包括未上架的历史素材。

未经所有者逐项同意，不修改原图或锁。获准换图时优先在新路径追加原料，提供旧、新样张及差异，仅更新已获准条目的指纹并走原有审核。新增永久身份在发布时追加保护记录。不能通过全量刷新锁来消除告警。回退时恢复之前的生成器和相应索引，保留已公开素材提交。

## 图册工作台

自选清单只保存公开固定地址。匹配器读取 [Proxy Group] 和 [Policy Group] 段的等号左侧名称，忽略节点和参数。不会改写配置。复制的 icon-url 参数适用于 Surge，Loon 可用自选 JSON。文件最大 4 MB，最多 500 个分组。页面没有图标时检查目录加载，勿把空结果导作替代订阅。

## 工作台验收

自选后展开「并排比较」，支持 16、24、32、48、64 CSS 像素浅深底对照。下载分包按地区类型或应用透明款标签筛选，独立于自选清单。透明款指目录标记的版本，不代表所有带 Alpha 通道的 PNG。

可选的浏览器回归测试需要 Playwright 和 Chromium。先在仓库根目录运行 `python -m http.server 8844 --bind 127.0.0.1`，再在另一终端运行 `python scripts/check_studio_browser.py`。可用 CGC_BROWSER 指向 Chromium。测试使用合成分组并阻断外部 HTTPS，验证本地交互和导出，不检查公网图像显示。

## 深浅底辨识度与选款

原始 review 项保留。review.json 的 triage 把优先项、色差提示、地图、旗帜、细线字标与普通重心提示分开，避免将正常旗面分色误作位移。图库只读，计算不会改变任何发布 PNG。

在 24、32、48 px 的浅底和深底样张上，visibility 的第一项为亮度对比达到 1.5 倍的像素面积比例，第二项为任一 RGB 通道与底色相差至少 64 的面积比例。三档第一项均低于 1.2% 时，如果三档第二项也都低于 1.2%，记作 weak；其余记作 color。该启发式筛查对局部字标、图标内部对比和极细几何有局限，不能代替视觉复核。

图册按永久 ID 标出深浅通用首选。正式索引将首选放在同应用最前面。经确认并入同应用其他款的旧图保留历史固定地址，替换关系登记在 artwork-review.json 的 removals 中。旧身份不再用于其他图案。自选图标按固定地址导出。

## 独立尺寸校样与重复候选

打开任一图标的「多尺寸校样」，可在四种背景下检查 16、20、24、28、32、40、48、64 个 CSS 像素的显示。实际设备像素数取决于屏幕倍率。复核时优先检查 24 与 32 px，再看两端尺寸。

完整构建中，proof 继续使用原校样路径，便于跨版本对比。linear 提供线性光模拟。按 sRGB 解释输入，将 RGB 线性化后乘以 Alpha，从源图分别对五档尺寸做 Lanczos 采样，限制透明边缘溢出，叠加背景再编码。此模拟不替换原始图标，也不声称复现某个客户端的内部算法。

registry.json 的 silhouette 记录 Alpha 至少为 128 的外框、相对偏移、按 Alpha 加权的重心、有效面积以及远离主体的微弱像素数。边缘提示可能来自设计阴影，不能据此裁切或移动图标。

review.json 保留原始 similar 列表。pairReview 先按 32 px 浅深底合并后的 RGB 平均绝对差排序，另记至少一个通道相差超过 24 的像素占比。按同应用、跨应用、地区、跨库分组。自动比较不判定品牌或地理语义，禁止用近似分数自动移除图标。收录总数需要减少时，先申请维护者批准。

## 安装与离线图册

经 HTTPS 或本地 localhost 发布；静态托管须原样提供同路径的
`gallery-sw.js`（JavaScript MIME）、`gallery.webmanifest` 与两个 PNG 图标。
首次在线打开并等目录显示后可添加到主屏幕。断网重开会使用上一次完整校验的公开目录，
并仅显示已缓存的固定图预览（最近写入最多 240 张）。浏览器清理站点数据或收回
存储空间后需重新在线加载。恢复联网会校验一整套目录，成功后切换；旧固定导入地址不受影响。

## 视觉索引与拼音

在独立的分析环境安装 ai-edge-litert==2.4.1、pypinyin==0.55.0 及仓库固定依赖。使用 [MediaPipe MobileNet V3 Small 浮点模型](https://storage.googleapis.com/mediapipe-models/image_embedder/mobilenet_v3_small/float32/1/mobilenet_v3_small.tflite)，脚本会检查模型和源图 SHA-256。先完整构建，再运行以下命令。

```sh
OPENBLAS_NUM_THREADS=1 python scripts/build_discovery.py ../cgc-release /tmp/m.tflite
```

模型对深浅底分别提取并归一化 1,024 维向量。拼接后按余弦相似度返回同一类型内最多六个不同文件，包含同品牌变体。相似不代表同品牌。图册只下载 docs/discovery.json，不接收用户图片。每次换图重新构建并同步到图册静态目录。旧记录的固定提交前缀不匹配时跳过该项。地区短代码优先，应用支持全拼和首字母。

## App Store 图源巡检

运行 `python scripts/store_watch.py /tmp/store-report.json`。按商店和数字 ID 批量匹配，有 Bundle ID 时再校验它。比较去掉缩略图尺寸后的路径。路径变化可能只是重新发布，需复核图案；路径相同也不保证像素相同。报告只做提示，不下载替换素材、不修改订阅。每周三北京时间 09:31 的 GitHub Actions 任务保存 14 天报告。

每周任务默认启用 `--pixels`。本地追加该参数需安装 requirements-release.txt。仅对路径变化项下载新旧 100×100 缩略图，相同 URL 对只测一次。报告中 visual.result 依次区分文件相同、解码 RGB 相同、轻微差异、需复核及无法核验。轻微差异要求每通道平均绝对误差低于 2，且任一通道差值超过 24 的像素占比低于 1%。缩略图不能证明原图完全一致。复核时须对照库内版本，避免引入限时角标或覆盖定制图。

遇到短暂网络错误，单个 100 px 缩略图最多重试两次。404、意外跳转及 TLS 校验错误会直接记为无法核验。

## 图册部署和缩略图

构建完整资源表和视觉索引后，运行 `python scripts/build_site.py ../cgc-release ../cgc-dist`。输出目录需为仓库外的新目录。脚本核对资源表中的每个固定地址和原图摘要，再生成透明通道完整的 128 px WebP 预览。将输出目录用作图册站点的 dist。预览路径含完整提交号和素材路径，后续主分支换图时，本站未提供的新预览会请求该条原 PNG。校样、原尺寸视图、订阅及复制链接继续使用固定 PNG。每次部署重新构建预览，GitHub 仓库无需提交缩略图。

## 小尺寸显示与矢量母版

图册的单图校样提供 16、20、24、28、32、40、48、64 CSS px，使用白、浅灰、深灰、黑四种背景。离线运行 `python scripts/check_retina.py ../cgc-release /tmp/retina.json` 可模拟同样八档逻辑尺寸在 2× 和 3× 的显示。每个数组按黑、深灰、浅灰、白排列，记录任一 sRGB 通道与背景相差至少 48 的像素占比。相同物理尺寸共享测量结果。该指标包含底板，细线和负空间须对照校样。客户端实际缩放还取决于设备和软件。

在 Node 环境安装 Playwright 和 Chromium 后，用 `node scripts/render_vectors.cjs ../staging` 把 docs/artwork/retina 的母版导出至新目录。可用 CGC_BROWSER 指定 Chromium。渲染仅用于受信的本地矢量稿。发布前逐图核验，沿用固定链接的发布流程。

- 应用字标来自 Sources.json 中相应的固定资源。cal-black、grab、n8n、docs_public_favicon 分别对应 Cal.com、Grab、n8n、InvokeAI。图形沿用源文件配色，Uber 反白，使用库内连续圆角轮廓。
- 地图采用 [Natural Earth 固定版](https://github.com/nvkelso/natural-earth-vector/tree/f1890d9f152c896d250a77557a5751a93d494776/geojson)。安装 shapely==2.1.2 后从仓库根目录运行 `python scripts/map_vectors.py /path/to/ne_10m_admin_0_countries.geojson`。保留原投影及远岛筛选规则，按 288 px 画布简化单个多边形，容差 0.48 px，以同色描边增强小图显示。该轮廓用于图标识别。

## 图册发布版本与回退

发布预检生成 `docs/gallery-release.json`。目录、地区分组、Stable 资料、相似图／拼音索引和历史快照必须属于同一份清单。浏览器在托管站点先查主分支的固定提交，再读取并校验这套文件；任一核心文件缺失或摘要不符时，整套切到站点随附目录，再尝试浏览器上一次完整验真的目录。详细图源按当前清单延后读取，不跨版本填补。只缓存公开目录文件，不缓存上传的配置、搜索词或自选清单。单图预览未生成时仍回退到该条相同固定版本的 PNG。

`python scripts/build_site.py ../cgc-release ../cgc-dist --commit <published-sha>` 会打包同版本备用数据和预览。已有站点只更新数据时，可在同一份站点版本内以 `python scripts/gallery_release.py --bundle /path/to/dist --commit <published-sha>` 同步全部目录数据；`gallery-release.js` 与 `index.html` 则随相同发布版本部署。故障时回退整份站点版本，不逐个回退清单。原有 Surge / Loon 根目录导入和固定 PNG 地址保持不变。

## 旗帜选版与增量构建

官方核对稿、历史档案、现用 Qure 原图和现用 Qure 风格旗帜分别登记。预检禁止官方平涂或历史款误入现用旗帜列表，有 Qure 原图的地区不能同时发布另一枚旗帜版本。以发布基准运行时单列现用旗帜差异，与 Stable 配置链接影响报告区分。

`scripts/build_discovery.py` 与 `scripts/build_site.py` 支持 `--cache /path/outside/repo`，也可设置 `CGC_DERIVATIVE_CACHE`。缓存按源 PNG 的 SHA-256、尺寸、算法与依赖版本隔离；源文件和缓存内容均校验，损坏就重算。未变化图片复用视觉特征和 WebP 缩略图；相似图排名仍用现行全量特征重排，以免漏掉新图对旧图的影响。普通预检只移除对不上当前图源的过期索引，不运行模型；换图批次用增量命令补齐。完整审计继续用既有发布检查和定期巡检，无需为每枚图开启一条 GitHub 工作流。

真机版本、导入与离线验收请另按 [设备验收清单](DEVICE-ACCEPTANCE.md) 记录。现用条目更新不需要改旧固定链接。
