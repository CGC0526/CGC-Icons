# 维护与发布

## 一份主清单，生成客户端索引

- 新增、改名、调整位置、改来源或更新图片，先改 `IconSet/Qure-Color-Apps/Sources.json` 的 `icons`。同一应用的变体相邻，分类连续，不手改导入索引。
- `Flags.json` 保持独立。VPN 是应用 VPN 分类的精选视图，补充排序偏好 `vpn_preferred_ids` 与例外写在 `catalog-policy.json`。新增 VPN 条目会按应用分类顺序补入；已经不存在的排序偏好会告警。
- 发布应用更新时，在 `catalog-policy.json` 更新 `apps_updated_on`；别名用 `search_aliases_by_id`，不重复建立图标。用 `python3 scripts/catalog_identity.py --assign` 仅为新款分配永久 `icon_id`；移动分类、改展示名或换 PNG 时，必须保留原款 ID。不借用旧 ID 指代另一个 App。
- 设计和复核地区图标时参照[地区组图标规范](IconSet/Qure-Color-Area-Extended/DESIGN-STANDARD.md)。
- 地区旗帜、缩写、地图的永久 ID 统一登记在 `catalog-policy.json` 的 `regional_assets_by_id`。新增款分配一个未使用的 `flag-…` ID，把它指向 `IconSet/Qure-Color-Area-Extended/` 下的相对 PNG 路径。换提交版本但路径不变，不用改登记；换文件名或移动路径只改对应值，保留键和此前已公开的链接。展示名称不决定 ID。
- 地区导入文件 `Flags.json` 不加 ID 字段。发布预检拦截漏登记、重复绑定、旧 ID 消失或被误换；经明确同意下架时才把该 ID 的值置为 `null` 保留编号，仍须走原有的图标下架审核。
- 生成器同步客户端索引、应用分类范围、首页数量；图册只读独立的轻量快照，完整出处在查看详细图源时再读。在线图册读取 `main` 的轻量目录；站点界面本身单独部署，不要把 GitHub Pages 当作当前入口。

## 一次发布、一个 PR

使用 [快速入门](docs/TOOLS-QUICKSTART.md) 的 Python 3.12 环境。依赖版本只写在 `requirements-release.txt`；本地和 GitHub Actions 都从这里安装。先更新 `origin/main`，从它建本批的发布分支，并保留其完整提交号作为 `BASE`。同一目标内的样稿、微调和修错都先留在本地；不要为每次尝试推新分支、写临时 workflow 或打开 PR。

有新 PNG 时，按下面的顺序操作。素材提交里只新增 `IconSet/` 下的 PNG，不写入任何会引用它的目录；旧图和旧路径保持原样。

```sh
BASE=$(git rev-parse origin/main)
BRANCH=release/icons-my-batch
ASSET=$(git rev-parse HEAD) # 此时 HEAD 是以 BASE 为唯一父提交的纯素材提交
python scripts/release_preflight.py assets --base-ref "$BASE" --asset-ref "$ASSET"
git push origin "HEAD:refs/heads/$BRANCH"
python scripts/release_preflight.py assets --base-ref "$BASE" --asset-ref "$ASSET" --online
```

这里的第二次检查按提交号逐图读回，确认公网 PNG 和 Git 内容完全一致。**仅在它通过后**，才把该提交号写进索引，并在**同一分支**提交清单和生成物。没有新 PNG（例如回退到已发布的旧图或仅改文档）时，跳过纯素材提交；如改了引用，仍需通过下面的线上验链。已经被目录引用的素材提交必须保持可达；合并后保留对应分支或其他引用，不要删除唯一的素材引用。

```sh
# 先暂存本批新增或修改的清单、图片与来源，再生成派生文件。
python scripts/release_preflight.py prepare
# 审阅并提交清单及生成物之后，先跑本地门槛：
python scripts/release_preflight.py local --base-ref "$BASE" --preview /tmp/cgc-preview.html
# 该步使用已公开的固定图，检查失败不合并：
python scripts/release_preflight.py links --base-ref "$BASE"
git push origin "HEAD:refs/heads/$BRANCH"
# 这时才从同一分支开一个 PR，等待 CI 通过后合并。
```

`prepare` 只在工作区生成派生文件，不提交也不上线；`local` 是和 PR CI 相同的离线预检，不读取公网图片；`links` 是第二道联网门槛。线上校验不要关闭。若主分支已更新，先同步新基准重新验收，不为临时失败另开 PR。新增图还应人工比对深浅底下 32 px 和约 104 px 的可辨识度。定期全库巡检与合并后的公开入口检查保留。CI 对仅改更新日志或历史文档导航的 PR/main push 使用严格白名单的轻量路径（同一 catalog 检查名）；任何未知、删改路径类型、异常基准、源证据、标准、索引、脚本、测试、工作流或其他变化都走完整预检。PR 的固定链接门槛独立保留；手动触发和每周巡检永远执行完整预检。

## 分支与素材历史

- 合并后可精简已结束、无独有历史且已证明其提交在 `main` 可达的分支；先核查公开目录、固定目录快照、历史出处、Stable 溯源及直接使用分支名称的地址，不能仅凭分支名字或 PR 已合并就删除。分支名称若属于公开地址的一部分则保留。
- 若素材或固定链接所指提交不在 `main` 的祖先中，保留现有保护分支或经逐项验链确认后建立持久保护引用；在无可靠证据、未完成验链或有独有历史时不删除分支。历史 PNG、永久 ID、现有固定链接、导入入口及原始来源证据不受影响。

## 链接类型、发布验链和回退

- 固定导入入口仍是根目录 `Apps.json`、`VPN.json`、`Flags.json`，客户端 JSON 结构不变。带完整 Git 提交号的 PNG 是锁定外观的固定单图。只有 `Stable/Index.json` 里登记过的稳定路径才会跟随维护更新。图库绑定 `stable_links_by_id`，固定版和 Stable 来源版本不同时会明确显示并列对照，不按标题猜测。
- PR 只对新增或换过的固定 PNG 先联网检查：是静态 PNG、尺寸与发布图一致、文件摘要与发布树一致。重定向、错误内容、404 拦截；临时超时和限流有限次重试，仍无法验证就等网络恢复，不删除、下架或替换现有链接。全库定期巡查仍沿用原计划。
- 本地和 CI 统一用 `release_preflight.py local` 核对来源、目录与结构，用 `release_preflight.py links --base-ref <完整旧提交号>` 联网核对新增及改过的引用。链接没通过不合并。
- 图册的「固定目录快照」对应已验证的 Git 完整提交号，不替代日常导入地址。新增稳定发布点可用 `python3 scripts/restore_app_icon.py snapshot --from-commit <完整提交号> --label '简短名称' --apply` 验证并登记三份目录；默认省略 `--apply` 只预览，不写批次记录。
- 普通应用单图回退使用 `python3 scripts/restore_app_icon.py restore <icon_id> --from-commit <完整历史提交号>`。默认只预览，核对旧 PNG 及出处再加 `--apply`；没有永久 ID 的老提交还需传 `--legacy-name '完全相同的旧名称'`，歧义时停止。此命令只修改对应行及版本证据，不覆盖图片，不改 Stable 或配置。应用后重新运行目录、图册及出处生成器，再走 PR。先选择正确的同款变体，不拿同名产品或另一平台冒充上一版。

## 同款图标：只更新图册，还是一起更新 Stable？

先按永久 `icon_id` 查 `catalog-policy.json` 的 `stable_links_by_id`。未登记的条目只更新图册，不按同名推定匹配。已登记的同款，如明确要让 Surge 跟随，就把图册和 Stable 指向**同一个经复核的固定 PNG**，并按各自流程补齐版本出处、生成目录，放在同一个 PR。Stable 原地址和已有固定链接都不改。

```bash
python3 scripts/release_impact.py --base-ref <主分支完整提交号> \
  --icon-id app-nacy-policy --expect both
```

改完并提交到本地分支后再预演，命令只读两个提交，不写文件。只更新图册用 `--expect catalog-only`；只动 Stable 用 `--expect stable-only`。两边都改却指向不同固定版，不算同步通过。PR 日志会把实际影响分开显示；预演和 CI 都不会自动替换。合并进 main 后，独立 Actions 任务比对三个导入入口、图册目录与快照、Stable 清单，变更的 Stable 同时检查新直链、新固定图和上一版固定图。短暂缓存会重试，检查失败不自动回退；手机端是否仍显示旧缓存需另查。

## 更新或回退一枚稳定图标

固定来源必须是已经能公开读取的、带提交号的自有库 PNG。准备素材后，从新的分支预演。以下示例不会改动文件：

```sh
python3 scripts/release_stable.py update nacy --pin 'https://raw.githubusercontent.com/CGC0526/CGC-Icons/<素材提交号>/IconSet/Qure-Color-Apps/Icons/NACY-Policy.png'
python3 scripts/release_stable.py rollback nacy --from-commit '<旧版清单的提交号>'
```

- 预演会检查当前图片、固定来源、新图片和内容摘要。确认后为同一命令加 `--apply`，只写这一枚 PNG 和其 `Stable/Index.json` 记录。重新生成轻量快照，提交三者到同一个 PR。
- PR 会检查原有稳定路径有没有被删除、变更记录的固定来源能否取到、文件字节与来源是否一致。看到检查通过再合并；定期巡检负责在发布后发现断链。
- 回退前在 Git 历史中选该图标效果正常的清单提交。只回退这一个标识，其他图片和 Surge 配置不动。地址恒为 `main/Stable/Icons/<id>.png`，客户端如缓存旧图，刷新即可。
- 不删除已公开固定链接，不把用户的配置、规则、节点、订阅或令牌上传到公开仓库。

## 稳定图标视觉验收与图源留档

先覆盖所有稳定链接（目前 64 个），不重审或重导出未改的图片。PR 只为新增或换图的稳定链接生成 **24 / 32 / 104 px × 白底 / 深底** 旧版和新版对照，疑似缩小、偏移、贴边、浅色消失、边缘变弱或近似重复会有提示。检查摘要和 stable-visual-review 下载件在 Actions 运行页；零图片变化不上传空报告。

本地复核（在仓库根目录执行，需要 Pillow 13.0.0；BASE_REF 填本次修改之前的主分支完整提交号）：

    python3 scripts/stable_visual_review.py --base-ref "$BASE_REF" --output /tmp/stable-visual-review.html
    python3 scripts/stable_provenance.py --base-ref "$BASE_REF"

在浏览器以 100% 缩放打开报告。脚本只筛可疑变化，不能判断所有品牌原色、细线或辨识度：对照原图和预览检查是否有毛边、错抠白色、裁切或视觉太小，再决定合并。透明版微调后仍无法辨识就不新增；已经在用的稳定地址不要删除，保留最后通过的图。此流程不修改 Surge 配置。要查看当前所有稳定图标的基线，可改用 --baseline；不是要求把未改图重审一遍。

[稳定图标图源档案](Stable/Provenance.json) 已从已发布图片建立基线。每次实际换图或回退，给该 ID 追加一条，保留旧记录：artifact_sha 对应新 PNG，previous_sha 对应上一版，另填 date、kind、reference 和 note。说明从哪份可信素材开始，做了哪些裁切、去底、缩放或调色；回退记录注明恢复了哪版。不用旧导出图反复锐化或放大。首方和第三方记录公开的干净来源链接；截图重建写清依据和处理，但不写原截图链接、附件 ID 或原图。历史来源不足的标为 legacy-unverified，不要补写成官方原图。同名但不是同一版的应用不能当作它的确切出处。新改图必须有已知依据，回退到档案内曾发布的原样图除外。应用全库非稳定图仍使用 Sources.json，不要求批量迁移。

## 更新逐图来源登记

增改图标时按[登记说明](docs/rights/README.md)记录出处。新增文件先暂存，然后运行 `python3 scripts/build_rights_register.py`。生成的 CSV 与清单一起提交；CI 通过不等于取得授权或做过真机测试。

## 新图、换图与保留规则

**既有图标即使待核，仍保留图像、已有目录条目和链接。** 证据缺口只登记，不自动删减、移出索引或停用链接，不阻断无关改动。确需删减，由仓库所有者明确批准后再记录及执行。

新增或替换图像走 PR，在 `artwork-review.json` 的 `reviews` 记录与目标文件版本对应的 `fingerprint`、`status`、`reviewed_on` 和 `note`，并附上**准确来源或授权依据，至少一项**。只有来源时在机器记录使用 `source-only` + `source`，无需填写授权链接，公开出处表不加许可状态标签；有明确依据时用 `upstream-terms`、`project-owned` 或 `user-authorized` + `evidence`。历史 `provisional` 可保留。取自 App Store 或 TestFlight 的图片须在具体版本记录公开分发范围；不上传明确限制本用途的图，不记录私人截图链接、凭据或内部材料。自动检查不推定取得许可。

经过所有者明确批准的删减，才在 `removals` 记录相应 `fingerprint`、`approved_by`（CGC0526）、`approved_on` 和 `reason`。检查不会代为删除任何文件。
