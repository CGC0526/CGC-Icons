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
