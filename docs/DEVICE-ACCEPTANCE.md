# 真机验收清单

这张清单用于实际设备复查。Chromium 自动化或移动模拟不替代 Safari 真机、iOS 主屏幕 Web App 或 Surge/Loon 导入测试。记录设备型号、系统与客户端版本，以及验收时间；不要记录订阅密钥或个人配置。

| 实际设备 | 操作 | 预期 |
| --- | --- | --- |
| iPhone Safari | 竖屏与横屏各滚动一次；切浅色与深色；搜索 `GB`、`LA`、`xianggang`；打开地区详情并关闭；复制固定链接；导出自选 JSON | 无横向溢出，卡片和详情各自可滚；英国显示 UK；老挝与拉丁美洲保持独立；关闭后返回原列表；复制地址带完整提交号；导出仅含选中项目 |
| iPad Safari | 横竖屏、分屏下搜索、查看详情、复制及导出 | 筛选和详情不遮挡，滚动不跳失 |
| 桌面浏览器 | 键盘搜索、详情打开与关闭、两种主题、复制和导出 | 焦点可回到列表；导出内容与自选一致 |
| Surge 与 Loon iOS | 分别在临时配置或图标选择器导入 `Apps.json`、`VPN.json`、`Flags.json`；抽看应用原版、透明版、VPN、地区三款、旧固定图与 Stable 跟随图；在客户端支持的位置刷新缓存 | 三个入口可用，透明边缘正确；刷新后跟随入口采用新版，固定版外观不变；不更改正在使用的配置 |
| iPhone 主屏幕与桌面 Web App | 在线打开，确认目录已加载并浏览几枚图；添加到主屏幕后关闭页面、断网重开；恢复联网再观察目录版本 | 断网能打开上一次完整目录与已浏览成功缓存的预览；未缓存图片不保证离线；联网后整套目录一次切换，不混版 |

公开入口： [应用](https://raw.githubusercontent.com/CGC0526/CGC-Icons/main/Apps.json) · [VPN](https://raw.githubusercontent.com/CGC0526/CGC-Icons/main/VPN.json) · [地区](https://raw.githubusercontent.com/CGC0526/CGC-Icons/main/Flags.json) · [Stable](https://raw.githubusercontent.com/CGC0526/CGC-Icons/main/Stable/Index.json) · [在线图册](https://cgc-icon-catalog.pristinegenet1.chatgpt.site/)
