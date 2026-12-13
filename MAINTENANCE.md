# 维护与发布

## 一份主清单，生成客户端索引

- 新增、改名、调整位置、改来源或更新图片，先改 `IconSet/Qure-Color-Apps/Sources.json` 的 `icons`。同一应用的变体相邻，分类连续，不手改导入索引。
- `Flags.json` 保持独立。VPN 是应用 VPN 分类的精选视图，补充历史排序偏好与例外写在 `catalog-policy.json`。新增 VPN 条目会按应用分类顺序补入。已不存在的排序偏好会告警，不会生成虚假条目。
- 发布应用更新时，在 `catalog-policy.json` 更新 `apps_updated_on`；别名只改 `search_aliases`，不重复建立图标。
- 生成器同步客户端索引、应用分类范围、首页数量；图册只读独立的轻量快照，完整出处在查看详细图源时再读。GitHub Pages 如需启用，发布源选 `main` 的 `/docs`。

```sh
python3 scripts/generate_catalog.py
python3 scripts/build_gallery.py
python3 scripts/validate_catalog.py
python3 scripts/generate_catalog.py --check
python3 scripts/build_gallery.py --check
```

PR 检查生成物必须一致。也可手动运行 `python3 scripts/validate_catalog.py --network`，核对全部公开链接和尺寸。新图还应人工比对 32 px 和约 104 px 深浅底预览，检查裁切、原色和可辨识度。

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

新增或替换图像走 PR，先查该版本的来源与实际使用权限，再在 `artwork-review.json` 的 `reviews` 注册：键为检查给出的类型和标识，值包含 `fingerprint`、`status`（`upstream-terms` 或 `project-owned`）、`evidence`、`source`（自有作品可省略）、`reviewed_on`（YYYY-MM-DD）与 `note`。不写私人截图、凭据或内部材料；默认不收录缺乏可核实依据的新图。仓库所有者明确同意某一批先行收录时，可为具体文件写入 `provisional`，保留已有公开图源线索、核验缺口、`approved_by`（CGC0526）与 `approved_on`；不得把待核视为已获授权，不纳入明确禁止此用途的素材。自动检查仅验证记录与文件版本是否对应，不代替人工确认许可范围。

经过所有者明确批准的删减，才在 `removals` 记录相应 `fingerprint`、`approved_by`（CGC0526）、`approved_on` 和 `reason`。检查不会代为删除任何文件。
