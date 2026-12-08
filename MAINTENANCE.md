# 维护与发布

## 公开索引和入口

- 应用库变更同时更新 `Apps.json` 与 `IconSet/Qure-Color-Apps/Sources.json`。名称、图片地址与顺序一一对应；逐图来源和变体说明写入后者。
- VPN 专库是应用库内同名分类的精选索引。历史外观例外写在 `catalog-policy.json`，不为对齐计数增加重复款。旗帜保持独立。
- 图册源码为 `docs/index.html`，可下载后用浏览器打开；它从公开 GitHub 读取索引和缩略图。使用 GitHub Pages 时，发布源选择 `main` 分支的 `/docs`。
- 中文、英文及简称属于检索层，不用为检索复制同一图片。常用别名登记在 `catalog-policy.json`；显示名仍由发布索引决定。

## 发布检查

```sh
python3 scripts/refresh_overview.py
python3 scripts/validate_catalog.py
python3 scripts/validate_catalog.py --network
```

先验证结构和索引。联网检查会核对链接、PNG、尺寸及稳定图片内容。人工检查仍要对比浅色、深色的 32 px 和约 104 px。活动图不能冒充常驻款；四角透明不等于图标无底。

## 兼容约定

- 正式 JSON 导入 URL 不变；不删除已公开的提交固定图片。
- 新图先加入可追溯的素材提交，再更新索引和图源。
- 明确要更新某个策略组使用的图时，才修改同名 `Stable/Icons/` 图片，同步 `Stable/Index.json` 的固定来源与 Git blob 摘要；不以同名近似图替换。
- 不把用户的 Surge 配置、规则、节点、订阅或令牌放进公开仓库。
