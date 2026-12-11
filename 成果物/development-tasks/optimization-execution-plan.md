# 家庭点菜小程序优化执行计划

本计划把[可优化项](optimization-backlog.md)和[代码修复待办](code-fix-backlog.md)整理为可排期任务。扫描基线为 `main` 分支的 `4ff3106`，核对依据为当前源码与 [P4 验收记录](p4-acceptance-record.md)。

通用规则、发布门槛见[实施方案](../miniprogram-implementation-plan.md)，业务规则见[产品设计](../miniprogram-menu-design.md)。本计划只安排已确认范围内的改动；涉及业务规则变更的条目列入「待确认决策」，未确认前不排期。

## 1. 排期原则

- **两条泳道并行。** A 线为发布准备与自动化，B 线为体验与健壮性优化。两线共用文件和测试，但改动范围不相交，可同时推进。
- **先修「阻断使用」的问题。** 弱网下无法处理点单、编辑加载失败误覆盖、崩溃或数据丢失优先于视觉完善。
- **每项独立可验收。** 每个任务给出可复现场景和验证命令，完成即建工单关闭条件。
- **范围外不顺手改。** 涉及单家庭归属、成员平权、作者改删等已确认规则的改动，先走决策，不在优化批次内实施。

## 2. A 线：发布准备与自动化

| 编号 | 优先级 | 依赖 | 改动范围 | 交付 | 验收条件 |
| --- | --- | --- | --- | --- | --- |
| OPT-A1 | P0 | 无 | `code/backend/app/release_check.py`、`code/miniprogram/build.mjs` | 发布检查改为读取待上传产物 `code/miniprogram/dist/config.js` 中的 `environment` 与 `apiBaseUrl`，与预期环境及 `--api-base` 交叉校验 | 产物缺失、环境不符或地址与预期不一致时报错并退出非零；不再只信手填参数。[构建脚本](../../code/miniprogram/build.mjs#L48) · [发布检查](../../code/backend/app/release_check.py#L72) |
| OPT-A2 | P1 | OPT-A1 | 新增 `.github/workflows/ci.yml` | CI 运行小程序构建与后端单测，并在提供隔离 MySQL 时运行回归 | 构建和单测必须通过；缺少 `MEAL_TEST_DATABASE_URL` 时回归标记为未执行且 CI 失败，不能静默 skip 后显示通过。[测试入口](../../code/backend/tests/test_meal_flow.py#L32) |
| OPT-A3 | P1 | 无 | `code/backend/requirements.txt` 或新增锁文件 | 为验收环境固定后端依赖版本，保留主版本范围说明 | 同一锁文件重建环境后单测结果可复现。[依赖](../../code/backend/requirements.txt#L1) |
| OPT-A4 | P2 | OPT-A3 | `code/backend/tests/*` | 处理测试客户端弃用提示 | 在锁定版本上复现提示，升级或改用法后测试无弃用告警。 |

发布侧剩余工作沿用 [P4 验收记录](p4-acceptance-record.md#L23) 的 HTTPS、微信与 COS 配置、正式账号真机验收和恢复演练，不由本计划重复安排。

## 3. B 线：体验与健壮性优化

| 编号 | 优先级 | 依赖 | 改动范围 | 交付 | 验收条件 |
| --- | --- | --- | --- | --- | --- |
| OPT-B1 | P0 | 无 | `code/miniprogram/src/pages/order/detail.ts`、`detail.wxml`、`src/recipes.ts` | 点单详情先渲染文字、时间线和操作按钮，图片签名改为后台异步加载；对 `media_ids` 去重并限制并发 | 图片签名超时或部分失败时仍能接受、拒绝、取消；重复图片只签一次；慢请求返回不覆盖更新的状态。[详情加载](../../code/miniprogram/src/pages/order/detail.ts#L24) · [图片签名](../../code/miniprogram/src/recipes.ts#L23) |
| OPT-B2 | P0 | 无 | `code/miniprogram/src/pages/dish/edit.ts`、`edit.wxml` | 原菜谱读取失败时禁止保存并提供重试入口；失败不提交空字段，保留已填内容 | 弱网或读取失败后提交被拦截；重试成功后字段完整；新建与编辑两条路径区分处理。[菜谱编辑](../../code/miniprogram/src/pages/dish/edit.ts#L9) |
| OPT-B3 | P1 | 无 | `code/miniprogram/src/pages/home/home.ts`、`home.wxml`、`home.json` | 首页补加载态、下拉刷新和底部「去点菜」入口 | 首屏加载有占位；下拉刷新重新拉取；「去点菜」进入选菜页。[首页](../../code/miniprogram/src/pages/home/home.wxml#L3) |
| OPT-B4 | P1 | OPT-B3、决策 D1 | `home.ts`/`home.wxml`、`code/backend/app/recipes.py` | 分类筛选改为选择器，取值与产品一致，保留「全部」 | 选择后按分类筛选，空结果有空态；旧自由文本分类的菜谱仍可被查到或提示重选。[菜谱接口](../../code/backend/app/recipes.py#L79) |
| OPT-B5 | P1 | 无 | `code/backend/app/orders.py`（`list_orders`）、`code/miniprogram/src/pages/order/list.ts`、`list.wxml` | 点单列表显示对方昵称与时间；「我收到的」待处理置顶由服务端在分页前排序 | 待处理单即使原本在第二页也前置；翻页不重复追加；显示昵称和时间。[列表接口](../../code/backend/app/orders.py#L118) · [点单列表](../../code/miniprogram/src/pages/order/list.wxml#L7) |
| OPT-B6 | P1 | 无 | `code/miniprogram/src/pages/order/create.ts`、`create.wxml` | 选菜区补搜索或分类，数量改为步进控件；复用服务端搜索分页，切换筛选保留已选 | 搜索可定位菜品；数量加减不越界；筛选变化已选列表不丢。[选菜加载](../../code/miniprogram/src/pages/order/create.ts#L17) |
| OPT-B7 | P1 | 无 | `code/backend/app/orders.py`（`notifications`）、`code/miniprogram/src/pages/inbox/inbox.ts`、`inbox.wxml` | 消息列表补订单摘要（首菜名/道数/状态/对方）与时间；失效链接给出明确反馈 | 列表显示摘要与时间；打开已失效点单显示「这份点菜单已不可查看」而非空白或报错。[消息跳转](../../code/miniprogram/src/pages/inbox/inbox.ts#L25) |
| OPT-B8 | P1 | 无 | `code/backend/app/families.py`（`preview`）、`code/miniprogram/src/pages/index/index.wxml` | 邀请预览补邀请人、成员数与上限、有效期剩余、剩余名额；完善小程序码保存引导 | 预览显示上述四项；名额同时考虑家庭空位与邀请剩余次数；保存引导可操作。[邀请接口](../../code/backend/app/families.py#L180) · [邀请界面](../../code/miniprogram/src/pages/index/index.wxml#L41) |
| OPT-B9 | P2 | 决策 D2 | `code/backend/app/families.py`、`code/backend/app/models.py` | 评估并（经确认后）实现失效六位邀请码回收或号段扩容 | 以占用率与分配失败率为依据；回收方案不得让旧码指向其他家庭。[唯一约束](../../code/backend/app/models.py#L64) |
| OPT-B10 | P2 | 决策 D3、D4 | 设计文档、`code/miniprogram/src/pages/*`、`code/backend/app/*` | 按确认结果对齐原型：字段长度、点单标题、可选抖音标题、隐私政策/用户协议入口、独立引导页 | 设计、接口、页面三处取值一致；新增入口可跳转；变更处补对应验收。[页面设计](../miniprogram-menu-design.md#L364) |

## 4. 需要确认的决策

以下问题会改变接口或已确认的业务规则，实施前需产品确认。除 D1 只影响筛选实现外，其余均阻塞对应任务。

| 编号 | 问题 | 影响 | 建议 |
| --- | --- | --- | --- |
| D1 | 分类固定选项的取值，以及旧自由文本分类菜谱如何处理 | OPT-B4 | 已确认 2026-12-11：固定「荤菜/素菜/汤/主食/其他」，不迁移旧值；编辑旧菜品时要求重选，「其他」按 `NOT IN` 其余四类筛选 |
| D2 | 六位邀请码是否回收复用、缩短有效期或扩号段 | OPT-B9 | 已确认 2026-12-11：选方案 A，保持 6 位不复用，监控累计数（30 万告警、50 万前扩容至 8 位）；不做失效码回收 |
| D3 | 字段长度统一值（家庭名设计 32 / 实现 60，菜名设计 64 / 实现 60）；点单标题是否纳入首版 | OPT-B10 | 已确认 2026-12-11：家庭名 32（只收紧校验）、菜名 64（放宽迁移）；点单标题纳入首版，`title` 默认「今晚吃什么」可改 |
| D4 | 隐私政策/用户协议入口形式、是否保留独立引导页 | OPT-B10 | 已确认 2026-12-11：登录页勾选 + 两个静态协议页 + 「我的」入口 + 微信隐私授权，不做独立引导页；文本由我方提供 [模板](legal-documents-template.md) 由用户填写运营主体信息后回填 |
| D5 | 多家庭归属、成员权限变更、协同编辑 | 后续路线图 | 改变已确认规则，须重新确认需求后再评估，不纳入本批次 |

## 5. 里程碑与顺序

| 里程碑 | 内容 | 完成判据 |
| --- | --- | --- |
| M1（第 1 周） | OPT-B1、OPT-B2、OPT-A1（已完成 2026-12-11） | 小程序构建通过；弱网下可处理点单；编辑读取失败不误覆盖；发布检查读取实际产物 |
| M2（第 2 周） | OPT-B3、OPT-B5、OPT-B7、OPT-A2、OPT-A3（代码完成 2026-12-11，CI 待首次运行） | 列表与消息可用性补齐；CI 能构建、跑单测并明确回归状态 |
| M3（第 3 周） | OPT-B6、OPT-B8；D1/D3/D4 已确认，含 OPT-B4、OPT-B10（已完成 2026-12-11） | 选菜与邀请体验补齐；字段与入口对齐 |
| M4 | 真机验收与发布签收；OPT-B9、OPT-A4 视评估（本地项完成 2026-12-11，真机待环境） | 按[发布门槛](../miniprogram-implementation-plan.md#L59)签收 |

M1 三项不依赖任何待确认决策，可立即开工。

## 6. 验证方式

- 小程序构建与类型检查。从仓库根目录执行 `npm --prefix miniprogram run build`，或按 [README](../../README.md#L33) 的 `npm.cmd` 形式。
- 后端单测与回归。设置 `MEAL_TEST_DATABASE_URL`、`PYTHONPATH=backend` 后执行 `.venv/Scripts/python -m unittest discover -s code/backend/tests -v`。
- 发布检查。先按 [README](../../README.md#L89) 用目标环境构建小程序，再设置 `PYTHONPATH=backend` 执行 `.venv/Scripts/python -m app.release_check --api-base <实际 HTTPS 源地址>`；检查默认读取 `code/miniprogram/dist/config.js` 并交叉校验环境与地址。
- 前端体验项用开发者工具网络限速与请求失败模拟复现验收场景，必要时在体验版真机复核。

## 7. M1 执行记录（已完成）

2026-12-11 完成 OPT-B1、OPT-B2、OPT-A1。

- **OPT-B1（点单详情渐进渲染）**：`code/miniprogram/src/pages/order/detail.ts` 引入请求序号 `seq` 丢弃过期响应，先渲染文字、时间线与接受/拒绝/取消按钮，再经 `loadImages` 异步补图；`code/miniprogram/src/recipes.ts` 新增 `imageMap`（`media_id` 去重、4 并发、单张失败不影响其它），`images()` 复用同逻辑；`code/miniprogram/src/pages/order/detail.wxml` 增加「图片加载中…」占位。验收：`npm --prefix miniprogram run build` 通过。
- **OPT-B2（菜谱编辑防误覆盖）**：`code/miniprogram/src/pages/dish/edit.ts` 增加 `loaded`/`loadFailed` 状态与 `retry()`，读取失败时 `save()` 直接拦截并提示，图片异步加载不阻塞文字字段；`code/miniprogram/src/pages/dish/edit.wxml` 增加重试卡片，保存、选图、移除在未加载成功时禁用。新建菜谱 `loaded` 初始为真，编辑路径加载成功后才允许保存。
- **OPT-A1（发布检查读产物）**：`code/backend/app/release_check.py` 新增 `--artifact-config`（默认 `code/miniprogram/dist/config.js`）及 `read_public_config`/`origin_of`，校验产物 `environment` 与服务端 `APP_ENV`、`apiBaseUrl` 与 `--api-base` 一致，产物缺失或不可解析时报错。`README.md` 发布检查步骤补充构建前置。
- **验证结果**：trial 产物配一致地址无产物告警；`--api-base https://other.example.com` 输出「构建产物 API 地址与 --api-base 不一致」；`APP_ENV=production` 输出「构建产物环境 trial 与服务端 APP_ENV production 不一致」；`--artifact-config` 指向不存在文件输出「无法读取小程序构建产物配置，请先执行 npm --prefix miniprogram run build」。四种情况均退出非零（缺少真实微信/COS 配置时本就会非零）。
- **未执行**：后端单测与隔离 MySQL 回归；本机无 MySQL/Docker 且未设置 `MEAL_TEST_DATABASE_URL`，留待 OPT-A2 的 CI 解决。
- **未改动**：`code/miniprogram/build.mjs` 已写入 `environment` 与 `apiBaseUrl`，无需修改。

## 8. M2 执行记录（代码完成，CI 待首次运行）

2026-12-11 完成 OPT-B3、OPT-B5、OPT-B7、OPT-A2、OPT-A3 的代码与本地验证。

- **OPT-B3（首页体验）**：`code/miniprogram/src/pages/home/home.ts` 首屏先渲染文字卡片再经 `loadCovers` 异步补封面，新增 `loading`、请求序号 `seq` 防过期响应，`onPullDownRefresh`/`onReachBottom` 支持刷新与翻页；`home.wxml` 增加加载占位、两类空态、错误态与底部「去点菜」；`home.json` 开启 `enablePullDownRefresh`。
- **OPT-B5（点单列表）**：`code/backend/app/orders.py` 新增 `member_names` 批量取名，`list_orders` 返回 `sender_name`/`receiver_name`；`role=received` 时以 `case((Order.state == "sent", 0), else_=1)` 把待处理置顶，且该排序在 `offset/limit` 之前生效。`code/miniprogram/src/pages/order/list.ts` 计算对方昵称与 `shortTime` 时间，翻页追加；`list.wxml` 展示对方、状态与时间。
- **OPT-B7（消息中心）**：`notifications` 接口每条附 `order` 摘要（首菜名 `title`、道数 `count`、`state`、对方 `other_name`、`created_at`）；`inbox.ts` 渲染摘要+时间+状态，`open()` 对 `read` 的 404 跳过但继续跳转详情，由详情页给出「这份点菜单已不可查看」；`inbox.wxml` 增加摘要行。
- **OPT-A2（CI）**：新增 `.github/workflows/ci.yml`。后端 job 用 MySQL 8.4 service，`MEAL_TEST_DATABASE_URL` 指向该库，先 `alembic upgrade head` 再跑 `python -m unittest discover -s tests -v`；用 `tee` 留存日志并新增「出现 skipped 即失败」步骤，避免 MySQL 未就绪时静默 skip 显示通过。小程序 job 用 `npm ci` + `npm run build`。
- **OPT-A3（依赖锁定）**：新增 `code/backend/requirements.lock`（venv 中 Python 3.12.14 的 `pip freeze` 排序结果，37 个包，如 fastapi 0.167.0、SQLAlchemy 2.0.59、alembic 1.20.1；M4 处理 OPT-A4 时追加 `httpx2` 依赖后为 45 个包）；`README.md` 新增「持续集成」小节说明锁文件用途与 CI 行为。
- **测试**：`code/backend/tests/test_meal_flow.py` 在 `test_recipe_order_notification_and_leave` 中新增断言：通知摘要字段、`/orders?role=received` 首条为本单且带 `sender_name`/`receiver_name`。
- **验证结果**：`npm --prefix miniprogram run typecheck`（tsc --noEmit）与 `npm --prefix miniprogram run build` 通过；`app.orders` 可导入且 `ORDER BY CASE WHEN state='sent' THEN 0 ELSE 1 END` 能编译到 MySQL 方言；`python -m unittest discover -s tests -v` 本地 12 项通过（8 项 MySQL 用例按设计 skip）；`test_callbacks` 通过。
- **未执行**：完整 MySQL 回归与 GitHub Actions 首跑（本机无 MySQL/Docker，未推送远端）；CI 首次运行后用运行结果回填本节。

## 9. M3 执行记录（已完成）

2026-12-11 完成 OPT-B4、OPT-B6、OPT-B8、OPT-B10（含 D1、D3.1、D3.2、D4）。

- **OPT-B4（分类选择器）**：`code/backend/app/recipes.py` 新增 `CATEGORIES = ("荤菜", "素菜", "汤", "主食", "其他")` 与 `DishInput.known_category` 校验；`GET /dishes?category=其他` 以 `DishVersion.category.notin_(CATEGORIES[:4])` 匹配其余分类（含旧自由文本值）。`code/miniprogram/src/pages/home/home.ts|home.wxml` 把分类文本输入改为 `picker`（全部/荤菜/素菜/汤/主食/其他）。`edit.ts|edit.wxml` 分类改为选择器，旧分类不在选项时提示重新选择。
- **OPT-B6（选菜搜索与步进）**：`code/miniprogram/src/pages/order/create.ts` 菜谱列表改为服务端分页（`page_size=30`）与 `search` 关键字筛选，`searchDish`/`moreDishes` 支持搜索与加载更多；已选菜品保留在 `selected`，切换搜索不丢选择；`addDish` 支持按 id 拉取详情（从菜品详情页进入时可用）。数量由 `type=number` 输入改为 −/＋ 步进按钮（1–99）。`code/backend/tests/test_meal_flow.py` 增加非法分类 422 断言。
- **OPT-B8（邀请预览）**：`code/backend/app/families.py` 新增 `preview_view`，`/invites/preview` 返回 `inviter_name`、`member_count`、`capacity`、`remaining_slots`、`remaining_uses`（同时受限家庭空位与邀请剩余次数）、`expires_in_seconds`；`index.wxml/ts` 展示邀请人、人数、剩余名额与有效期，并在小程序码下增加长按保存引导。
- **OPT-B10（D3.1/D3.2/D4）**：
  - D3.1：`FamilyInput.name` 收紧为 32（DB 仍 `String(60)`）；`DishInput.name` 与 `models.DishVersion.name` 放宽到 64，新增迁移 `code/backend/migrations/versions/0009_order_title_and_dish_name.py`（`alter_column` 加宽 + 新增 `orders.title`）。
  - D3.2：`models.Order` 新增 `title String(40) NOT NULL DEFAULT '今晚吃什么'`；`OrderInput.title`（≤40）为空时取默认；`order_view`、`list.wxml`、`detail.wxml`、消息摘要均展示标题；默认「今晚吃什么」。
  - D4：`index.wxml` 登录前勾选「我已阅读并同意《用户协议》《隐私政策》」，未勾选阻止登录并提示；新增 `pages/legal/privacy`、`pages/legal/terms` 两页并在 `app.json` 注册，「我的」页底部提供入口；`signIn` 调用 `wx.requirePrivacyAuthorize`。协议文本按 [模板](legal-documents-template.md) 起草，2026-12-11 已按用户提供信息回填（个人开发者、辽宁省大连市甘井子区、862247604@qq.com、2026-12-11）。
- **验证结果**：`npm --prefix miniprogram run typecheck`（tsc --noEmit）与 `npm --prefix miniprogram run build` 通过；`app.json` JSON 校验通过；`python -m py_compile code/backend/app/*.py` 通过；`python -m unittest discover -s code/backend/tests` 12 项通过（8 项 MySQL 用例按设计 skip）；`alembic heads` 为 `0009 (head)`。`test_ready` 期望版本已同步为 0009。
- **未执行**：真实 MySQL 上执行 0009 迁移与完整回归；GitHub Actions 首跑。
- **待用户确认**：用户协议与隐私政策中的运营主体名称、联系邮箱、数据存储期限等占位信息。

## 10. M4 执行记录（本地项完成，真机与发布待环境）

2026-12-11 完成可在本地执行的 M4 项；真机、目标环境与发布签收待用户侧配置。

- **OPT-A4（测试客户端弃用提示）**：在锁定版本上复现两类告警——Starlette `TestClient` 提示改用 `httpx2`，Alembic 提示缺少 `path_separator`。处理：`code/backend/requirements.txt` 增加 `httpx2>=2.18,<3` 并安装 `httpx2==2.18.1`（运行时 `httpx` 仍保留，微信请求使用）；`code/backend/alembic.ini` 增加 `path_separator = os`；重新生成 `code/backend/requirements.lock`（45 个包）。验证：`.venv/Scripts/python -W error::DeprecationWarning -m unittest discover -s tests` 12 项通过、零告警（8 项 MySQL 用例按设计 skip）。
- **OPT-B9（邀请码容量评估，D2 已确认方案 A）**：输出 [六位邀请码容量评估](opt-b9-invite-code-evaluation.md)。结论：6 位码在累计 30 万次邀请内单次创建失败概率低于 1e-6，可先发布并监控累计数；确认长期规模后按方案 B 扩到 8 位（`String(8)` 迁移，前端 `maxlength=24` 无需改）；不建议回收复用失效码。D2 已确认选 A：保持 6 位、不复用，`README` 增加容量监控说明（30 万告警、50 万前扩容）。
- **发布签收清单**：新增 [M4 真机验收与发布签收清单](m4-release-signoff-checklist.md)，按实施方案发布门槛逐项标注「已具备/本地已验证/待真实环境/待用户」。
- **本地验证**：`npm --prefix miniprogram run typecheck`、`npm --prefix miniprogram run build` 通过；`python -m py_compile code/backend/app/*.py` 通过；`alembic heads` = `0009 (head)`；后端单测 12 项通过。
- **未执行（待用户/环境）**：真实 MySQL 上执行 0009 迁移与完整回归；微信模板/COS 配置、体验版上传、正式账号真机验收、目标环境备份恢复与回退演练、GitHub Actions 首跑；对外发布未签收。域名 `chishenmene.online` 已注册并提供注册证书，但当前无 DNS A 记录、无 SSL 证书、未确认 ICP 备案；Nginx 示例见 `code/deploy/nginx/chishenmene.online.conf`。
