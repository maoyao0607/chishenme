# 原型源文件归档（Google Stitch 原型设计）

本文件记录 `miniprogram-prototype-source-google-stitch.html` 的来源与用途，用于追溯 UI/UX 改版的原始设计依据。

## 文件信息

- **归档文件名**：`成果物/miniprogram-prototype-source-google-stitch.html`
- **原始文件名**：`google  stitch 原型设计.html`（桌面导出件）
- **来源**：Google Stitch 导出的 HTML 原型
- **归档日期**：2026-12-11
- **大小**：211,159 字节（约 206 KB）
- **MD5**：`09301dc2774c4c19d8c964a6ce5e079e`
- **编码**：UTF-8

## 内容结构

单个 HTML 文件内按顺序拼接了 **9 个完整页面**（每个都自带 `<!DOCTYPE html>`、Tailwind CDN 与自定义主题），对应小程序的 9 个界面：

1. 菜谱首页（Recipe Home）
2. 发起点单（Order Create）
3. 菜谱详情（Recipe Detail）
4. 点单详情（Order Detail）
5. 点单列表（Order List）
6. 我的家庭（Account & Family Hub）
7. 消息通知（Inbox）
8. 编辑菜谱（Dish Create / Edit）
9. 创建 / 加入家庭（Onboarding）

设计语言为 Material 3「柿红」主题（主色 `#A42504` / `#C73E1D`，暖白底 `#FFF8F6`），标题字体 Playfair Display、正文 Plus Jakarta Sans、数字 Sometype Mono，组件体系基于 Tailwind 自定义 token。

## 用途与对应关系

- 该文件是本次 **UI 1:1 复刻改版** 的权威设计源。
- 实现落地于 `code/miniprogram/src/`：设计 token 抽取为 `code/miniprogram/src/app.wxss`，各页面 WXML/WXSS 与原型结构一致；业务逻辑保持不变。
- 相关设计说明见 `成果物/miniprogram-ui-ux-redesign.md`，功能规格见 `成果物/miniprogram-functional-spec.md`。

## 查看方式

直接用浏览器打开即可。注意：页面依赖 CDN（Tailwind、Google Fonts），**需联网渲染**；离线环境字体与图标可能退化，但结构与配色仍可辨认。
