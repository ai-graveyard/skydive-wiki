# 官方素材来源记录 / Official asset sources

以下记录说明历史版本中的 OpenAI 素材来源。初始提交 `9ff4e6b` 已包含两个文件，并在中英文首页和幻灯片图表案例中内嵌了图标。未核实这些素材的再分发许可。当前源码改为链接官方页面，构建不再打包这些素材。旧提交仍包含原件。

These OpenAI assets appeared in commit `9ff4e6b`, including inline copies of the glyph on both homepages and both slide chart guides. This record documents provenance only. Redistribution permission has not been verified. The current build links to the official pages and omits the artwork. Earlier commits still contain it. See [OpenAI’s brand guidelines](https://openai.com/brand/).

获取与核对日期 / Retrieved: 2026-12-16

## skydive-glyph.svg

- 内容：Skydive 按钮的单色图形（波浪边缘徽章，中间镂空光标箭头）。
- 来源页面：ChatGPT Learn — Skydive，<https://learn.chatgpt.com/docs/features/skydive>
- 页面位置：“Get started”交互演示中 `aria-label="Press the Skydive button next to your profile"` 的按钮内联 SVG；同页步骤 1 “Press the Skydive button” 的屏幕阅读器文字 `Skydive` 后也使用同一图形。
- 交叉核对：与 OpenAI《Meet Skydive》配图 `skydive-chatgpt-entry-point.png`（alt：“The ChatGPT sidebar showing the Skydive icon and its Open Skydive tooltip.”）中侧边栏的 Skydive 图标形状一致。
- 原始片段 SHA-256（页面中 `<svg …>…</svg>` 原文）：`bda082b5b490272ca1da02df7c0dd4f4165cba7b263c1f4a47110ef2a17e387b`
- 处理：`<path>` 原样保留（`fill="currentColor"`，形状、比例未改），仅添加 `xmlns`、`role="img"`、`aria-label`，删除站点框架属性 `data-astro-cid-*` 和固定的 `width`/`height`。旧版页面曾内嵌相同的 `<path>`。
- 注意：这是界面中的单色图形，不是程序坞里的彩色 App 图标。OpenAI 没有单独公开彩色 App 图标文件。

## skydive-macos-dock-hover.jpg

- 内容：macOS 程序坞中的彩色 Skydive App 图标，上方提示名称“Skydive”。
- 来源页面：OpenAI — Meet Skydive（2026-12-14），<https://openai.com/index/meet-skydive/>
- 原图地址：<https://images.ctfassets.net/kftzwdyauwt9/5ON8TpNvUDmxxaoyZikbxL/83fc5ad49b8283ebe1a28876ed9550f6/skydive-macos-dock-hover.png>
- 原图 alt：“The Skydive icon in the macOS Dock, with its name displayed above it.”
- 原图：PNG，3840 × 2160，SHA-256 `887e3d94e70ddaafba01144de2140ba04a4904580e7c0a4d2070999a7d51923e`
- 处理：整图等比缩小为 1600 × 900，转为 JPEG（质量 86）以减小体积；未裁切、未改色、未添加元素。

## 未采用 / Not used

- `skydive-chatgpt-entry-point.png`（同出自《Meet Skydive》）：只用于核对图标形状，页面中改为链接到 OpenAI 原文，未存入本地。
- 未从官方截图中抠出或重绘彩色 App 图标。
