# 应用图标库清晰度复查 · 2026-12-08

## 排查范围

- [排查起点](https://github.com/CGC0526/CGC-Icons/commit/5c03bbec26e61cb6376ef0eef5d4a10fccfce9a1)：1,374 枚图标均可从固定版本解析和解码，均为 512×512 RGBA PNG；未发现重复名称、重复地址、像素内容完全相同的重复图或空图。512×512 是交付画布，不代表底图有 512 像素细节。
- 每张按选择器接近实际显示的 **104 px**，在深灰和白底分别渲染；对亮边、锯齿、低对比度和固有设计效果逐项区分。低锐度数值只用于筛查，不当作画风缺陷。
- 两次分类排序只改变顺序；近期 GitHub、Telegram 和 iMe 的更新没有改动这 13 枚截图中的图标地址。实际发现小尺寸底图和透明合成残边，未据此推断客户端缓存故障。

## 已修 13 枚截图图标

- Apple 4 枚：iCloud、iCloud · 透明、Apple 照片 · 透明、Apple 相机。iCloud 的云标重做抗锯齿，两版使用一致比例；照片去花瓣外围浅边；相机换用 1024 px 官方素材。iCloud 仍基于 Apple 144 px 原图，不宣称更高原生分辨率。
- Microsoft 9 枚：Microsoft SharePoint · 透明、Microsoft Defender 原版与透明版、Microsoft Azure · 透明、Microsoft Planner 原版与透明版、Link to Windows · 透明、Windows App 原版与透明版。采用对应 Microsoft 发布的 1024 px 素材，去掉透明标志的残白，保留构形和颜色。截图中的蓝色四格是 Windows App，不是 Windows 11 的独立系统标志。

## 本轮发现，尚未动这些图标

- **透明边缘优先复核：** Microsoft Loop · 透明的边缘不连续；Intune Company Portal · 透明的底缘有一道残白；天翼云盘 · 透明的内圈有不规则浅边。这三款的白底原版更清楚。
- **适用底色限制：** Mullvad VPN · 透明在浅底上有疑似去底留下的浅线，需要和同源基版核对；GUI.for.Clash 是白色主体，在白底上辨识度低，不是原图模糊。
- **原始素材偏小：** 33 枚的已记录底图小于 100 px。优先寻找同一版本的较大原图，不靠强锐化补不存在的细节。

| 图标 | 原始素材 |
| --- | ---: |
| 设置（iPhone） | 60×60 |
| iPhone 镜像 | 60×60 |
| 系统设置（Mac） | 60×60 |
| 终端 Terminal | 60×60 |
| App 启动器（Mac） | 60×60 |
| 活动监视器 Activity Monitor | 60×60 |
| 音频 MIDI 设置 | 60×60 |
| Automator | 60×60 |
| 蓝牙文件交换 | 60×60 |
| 启动转换助理 | 60×60 |
| 国际象棋（Mac） | 60×60 |
| ColorSync 实用工具 | 60×60 |
| 控制台 Console | 60×60 |
| 目录实用工具 | 60×60 |
| 磁盘工具 Disk Utility | 60×60 |
| DVD 播放器 | 60×60 |
| 字体册 Font Book | 60×60 |
| Grapher | 60×60 |
| 图像捕捉 Image Capture | 60×60 |
| 迁移助理 | 60×60 |
| 打印中心（Mac） | 60×60 |
| QuickTime Player | 60×60 |
| 屏幕共享（Mac） | 60×60 |
| 截屏（Mac） | 60×60 |
| 脚本编辑器 | 60×60 |
| 便笺 Stickies | 60×60 |
| 系统信息（Mac） | 60×60 |
| 文本编辑 TextEdit | 60×60 |
| VoiceOver 实用工具 | 60×60 |
| 词典（Mac） | 60×60 |
| 数码测色计 | 60×60 |
| 文心快码 Comate | 40×40 |
| Restream | 48×48 |
