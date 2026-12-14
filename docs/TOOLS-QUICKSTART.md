# CGC Icons 维护工具 · 快速入门

维护 Surge / Loon 图标订阅时，不必分别手改每份 JSON。本项目从一份主清单生成应用与 VPN 索引，在发布前校验生成物、路径和稳定图标来源，并提供按单图回退的工具。地区旗帜目录独立维护。

## 先跑一次，不改任何图标

需要 Git 和 Python 3.12。维护者在电脑或 CI 上运行；iPhone 只用仓库首页的导入入口。

```sh
git clone https://github.com/CGC0526/CGC-Icons.git
cd CGC-Icons
python3.12 -m venv "$HOME/.venvs/cgc-icons"
. "$HOME/.venvs/cgc-icons/bin/activate"
python -m pip install --only-binary=:all: --no-deps -r requirements-release.txt
python scripts/release_preflight.py local
```

统一入口与 GitHub Actions 使用同一环境和离线检查。预检校对目录、图册、逐图出处和单图回退等规则，不改图标和 Surge/Loon 配置。实际发布涉及新素材时，先运行 `assets` 检查、再公开能引用的固定素材，之后才更改目录；用 `links` 单独验证公网地址。完整分支和 PR 顺序见[维护流程](../MAINTENANCE.md#一次发布一个-pr)。

## 复现一次「手改索引被拦截」

在刚下载的独立副本中，先按上面的步骤确认通过。用文本编辑器把 `Apps.json` 第一枚图标的名称改为「演示占位」，只改这个生成文件。此时再运行 `python3 scripts/generate_catalog.py --check`，会报 `Apps.json` 过期。运行 `python3 scripts/generate_catalog.py` 后，同一检查应通过：索引恢复到主清单定义的名称。不要把这次临时修改提交到主分支。

正式维护时，应改 `IconSet/Qure-Color-Apps/Sources.json` 再生成索引。稳定单图的默认试跑与回退参数见[维护说明](../MAINTENANCE.md)。

## 只下载代码

[维护工具 v0.1.0](../releases/cgc-icons-tools-v0.1.0.zip) · [SHA-256](../releases/cgc-icons-tools-v0.1.0.sha256)

压缩包包含 Python 源码、测试、图册页面源码、CI 配置，以及许可说明。**不包含任何图标、品牌素材、图集数据、客户端配置或订阅。** 解压后可脱离本仓库运行稳定发布单元测试；完整索引验证需要上面的仓库检出。现有脚本仍保留 CGC 的路径和分类约束，不是一个开箱即用的通用图标库生成器。移植时请先看清这些约束。

欢迎在 GitHub Issues 提交可复现问题：附上客户端、版本、受影响的公开图标 URL 和预期结果，不要上传含令牌、节点或订阅地址的配置。[授权范围](../授权范围.md)
