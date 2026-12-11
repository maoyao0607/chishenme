# AI工作 目录说明

本目录保存设计阶段的一次性脚本、素材与预览，**不属于运行时产物**。应用源码在 `code/backend/` 与 `code/miniprogram/`，正式交付物在 `成果物/`。

## 目录结构

| 目录 | 内容 |
| --- | --- |
| `requirements-and-confirmation-log.md` | 需求与沟通确认记录。这是 `成果物/` 文档引用的唯一正式记录，请勿移动或改名。 |
| `scripts/` | 设计阶段生成脚本与冒烟测试（见下表）。 |
| `assets/` | 样式与数据中间产物：`_tw_raw.css`、`ms.css`、`text.css`、`icons.json`、`_classmap.json`。 |
| `proto/` | 按屏幕拆分的原始 HTML 原型（`screen1.html` … `screen10.html`）。 |
| `proto-wxml/` | 由 `proto/` 转换出的 WXML 片段（`screen1.wxml` … `screen10.wxml`）。 |
| `qa/` | 原型渲染截图（`qa_*.png`）与 HTML 预览（`screen*.html`）。 |
| `previews/` | 页面预览截图（`ui-preview-*.png`）与合并原型 `原型.html`。 |
| `archives/` | 归档：依赖清单、迁移 SQL、pip 审计报告。 |

## scripts/ 说明

| 脚本 | 作用 |
| --- | --- |
| `_split.cjs` | 将 `previews/原型.html` 按屏幕拆分为 `proto/screenN.html`。 |
| `_analyze.cjs` | 分析原型 HTML 中的 Tailwind 类（只读，打印统计）。 |
| `_convert.cjs` | 将 `proto/` 的 HTML 转换为 `proto-wxml/` 的 WXML。 |
| `_gen.cjs` | 生成小程序全局样式，写回 `code/miniprogram/src/app.wxss` 与 `assets/_classmap.json`。 |
| `_icons.cjs` | 向 `code/miniprogram/src/app.wxss` 注入图标字体。 |
| `_qa.cjs` | 生成 `qa/` 下的 HTML 预览。 |
| `_coverage.cjs` | 校验 `proto-wxml/` 引用的样式类是否已在 `app.wxss` 定义（只读）。 |
| `check_backlog_document.py` | 文档一致性校验（历史脚本，所引用的文件名已过时）。 |
| `smoke_meal_api.sh` | 本地 API 冒烟测试，**在仓库根目录**执行：`bash AI工作/scripts/smoke_meal_api.sh`。 |
| `smoke_meal_ui.cjs` | 小程序页面逻辑冒烟测试，需先构建 `code/miniprogram/dist`：`node AI工作/scripts/smoke_meal_ui.cjs`。 |

## 注意

- 生成脚本内部使用绝对路径 `E:/project/chishenmene/AI工作/`，且 `_gen.cjs`、`_icons.cjs` 会写回 `code/miniprogram/src`；重新运行前请先确认目标文件，避免覆盖正式源码。
- 本目录内容多为临时文件，提交前请确认是否确需纳入版本库。
