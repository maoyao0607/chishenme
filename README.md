# 家庭点菜小程序

本仓库包含微信小程序、API、数据库迁移和后台 Worker。产品和开发任务见[产品设计](成果物/miniprogram-menu-design.md)与[实施方案](成果物/miniprogram-implementation-plan.md)。

## 本地启动

在仓库根目录用 PowerShell 执行。需要 Python 3.12 或更高版本、Node.js 20 或更高版本，以及 Docker Compose 或可连接的 MySQL 8（本地 Compose 使用 8.4）。

```powershell
if (-not (Test-Path -LiteralPath code/.env)) {
  Copy-Item -LiteralPath code/.env.example -Destination code/.env
}
docker compose -f code/compose.yaml up -d --wait db
python -m venv .venv
.venv/Scripts/python -m pip install -r code/backend/requirements.txt
.venv/Scripts/python -m alembic -c code/backend/alembic.ini upgrade head
```

已有 `.env` 时将 `DATABASE_URL` 改为 `mysql+pymysql://` 连接串。接入现有 MySQL 实例时，为项目建立独立的空库（`utf8mb4`）和专用账号，再对该库执行迁移。连接串的用户名或密码包含特殊字符时，按 URL 编码。检查当前迁移版本可执行 `.venv/Scripts/python -m alembic -c code/backend/alembic.ini current`。原 PostgreSQL 数据如果需要保留，应先备份，再单独迁移数据。

分别打开两个终端，从仓库根目录启动 API 和 Worker。Worker 处理菜谱审核和新点单微信提醒任务。本地图片保存在 `code/.local-media/`。

```powershell
.venv/Scripts/python -m uvicorn app.main:create_app --app-dir code/backend --factory --host 127.0.0.1 --port 8000
```

```powershell
Push-Location code/backend
../../.venv/Scripts/python -m app.worker
Pop-Location
```

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
Invoke-RestMethod http://127.0.0.1:8000/api/v1/ready
npm.cmd --prefix code/miniprogram ci
npm.cmd --prefix code/miniprogram run build
```

构建后，微信开发者工具可导入 `code/` 或 `code/miniprogram/`。两个入口都指向 `code/miniprogram/dist/` 下的编译产物。仅在本地模拟器会话中勾选「不校验合法域名、web-view（业务域名）、TLS 版本以及 HTTPS 证书」。在「我的」用测试成员 A 创建家庭并取邀请码，切换到 B 加入。再切回 A，提交一道菜并待 Worker 发布后向 B 点单。B 可以在「点单」或「消息中心」打开点单。真机环境需要已配置的 HTTPS API 域名。

## 环境配置

| 环境 | 服务端 `APP_ENV` | 小程序 `MINIPROGRAM_ENV` | 微信适配器 | API 地址 |
| --- | --- | --- | --- | --- |
| 本地 | `local` | `local` | Mock | 默认 `http://127.0.0.1:8000` |
| 体验 | `trial` | `trial` | 微信 | HTTPS |
| 生产 | `production` | `production` | 微信 | HTTPS |

各环境使用独立数据库。体验和生产通过服务端注入 `DATABASE_URL`、`WECHAT_APP_ID` 和 `WECHAT_APP_SECRET`。配置加载时优先读取进程环境变量。小程序产物包含所选环境和公开 API 地址，AppID 通过微信开发者工具配置。

体验与生产构建示例。在新终端设置变量，再执行构建。

```powershell
$env:MINIPROGRAM_ENV = 'trial'
$env:MINIPROGRAM_API_BASE_URL = 'https://chishenmene.online'
npm.cmd --prefix code/miniprogram run build
```

## 接口契约与 Mock

API 使用 `/api/v1`。成功返回接口定义的数据。错误载荷统一为 `{"error":{"code":"INVALID_REQUEST","message":"请求参数不符合接口约定"}}`，客户端按 HTTP 状态与 `error.code` 分支。分页查询使用 `page`（从 1 开始）、`page_size`（默认 20，范围 1–100），响应包含 `items`、`page`、`page_size` 和 `total`。业务登录在 `POST /auth/login`，后续请求使用 `Authorization: Bearer <token>`。发送点单带 `Idempotency-Key`。

本机可通过 Swagger UI（`http://127.0.0.1:8000/docs`）调用下列联调路由。前缀为 `/api/v1/dev/wechat`，只在本地环境注册。

| 请求 | 输入示例 | 结果 |
| --- | --- | --- |
| `GET /accounts` | `?page=1&page_size=1` | 分页查看 A、B 的测试凭证与模拟身份 |
| `POST /login` | `{"code":"mock-alice"}` 或 `{"code":"mock-bob"}` | 不同 Mock OpenID，未知凭证返回 401 |
| `POST /text` | `{"content":"番茄炒蛋"}` / `mock:review` / `mock:reject` | 分别为 `pass` / `review` / `risky` |
| `POST /image` | `{"media_url":"https://example.test/pass.jpg"}` | 提交成功返回 `trace_id`，`reject.jpg` 模拟上游拒绝 |
| `POST /subscription` | `{"outcome":"success"}` / `unsubscribed` / `timeout` | 分别返回受理 / 409 未订阅 / 502 结果未知 |
| `POST /code` | `{"scene":"invite_test"}` | 返回带场景标记的 Mock SVG，占位预览用 |

平台验收见 [P0 微信账号能力记录](成果物/development-tasks/p0-wechat-capability-check.md)。

## MySQL 验收测试

准备独立测试数据库并执行迁移。从仓库根目录运行以下命令，使用实际测试库连接串。测试会写入测试数据。

```powershell
$env:DATABASE_URL = 'mysql+pymysql://meal:meal@127.0.0.1:3306/meal_test'
.venv/Scripts/python -m alembic -c code/backend/alembic.ini upgrade head
$env:MEAL_TEST_DATABASE_URL = $env:DATABASE_URL
$env:PYTHONPATH = 'code/backend'
.venv/Scripts/python -m unittest discover -s code/backend/tests -v
```

## 持续集成

`.github/workflows/ci.yml` 在每次推送 `main` 和每个 Pull Request 上运行两个任务：后端任务启动 MySQL 8.4 服务，执行迁移后跑 `code/backend/tests` 的验收用例；小程序任务用 `npm ci` 安装依赖并执行 `npm run build`。测试库连接串通过 `MEAL_TEST_DATABASE_URL` 注入，CI 中不依赖任何真实微信或 COS 凭据。

本地想复现 CI 的依赖版本时，用锁文件安装到虚拟环境。升级依赖后重新生成锁文件并一同提交。测试客户端使用 Starlette 推荐的 `httpx2`（已在锁文件中），运行时微信请求仍用 `httpx`。

```powershell
.venv/Scripts/python -m pip install -r code/backend/requirements.lock
```

## 体验环境与发布验收

服务端配置和微信开发者工具项目的 AppID 填好后，先用目标环境构建小程序，再从仓库根目录运行只读配置检查。检查会读取 `code/miniprogram/dist/config.js` 中的实际环境与 API 地址，与 `APP_ENV`、`--api-base` 交叉校验，避免上传本地构建。将示例域名换成小程序构建使用的实际 HTTPS API 源地址。

```powershell
$env:MINIPROGRAM_ENV = 'trial'
$env:MINIPROGRAM_API_BASE_URL = 'https://chishenmene.online'
npm --prefix code/miniprogram run build
$env:PYTHONPATH = 'code/backend'
.venv/Scripts/python -m app.release_check --api-base 'https://chishenmene.online'
```

- 体验和生产服务端按 `code/.env.example` 设置私有 COS 桶及访问凭据，验证图片签名链接和审核请求可访问。微信消息推送选用 JSON 安全模式，回调地址为 HTTPS API 域名下的 `/api/v1/wechat/callback`，并设置与后台一致的 Token 和 EncodingAESKey。
- **HTTPS 入口**：生产域名为 `chishenmene.online`，Nginx 反向代理示例见 `code/deploy/nginx/chishenmene.online.conf`（80 跳转 443，反代 `127.0.0.1:8100`，上传上限 10 MB）。证书可用腾讯云免费 SSL 或 Let's Encrypt；域名需完成 ICP 备案并在微信后台配置 request/upload/download 合法域名与回调地址。
- **HTTPS 校验**：DNS 解析到服务器后，用 `curl -I https://chishenmene.online` 应返回 200/4xx 且证书有效；小程序体验版构建后运行 `release_check` 交叉校验地址。
- 通知模板 ID 和两个模板字段键由正式 AppID 的实际模板确定。用体验成员在「我的」点击订阅，核对微信受理、设备通知和点单详情权限。拒绝授权和发送失败时验收站内消息。开发者工具中的 AppID、合法域名和体验版成员需在对应环境配置。
- 发布前用 `mysqldump --single-transaction` 备份项目库，再用 `mysql` 恢复到隔离库并核对迁移版本及关键数据。部署先迁移数据库，再更新 API 和 Worker。回退时暂停 Worker，回退应用版本并重新验收 API 和站内消息。
- Worker 日志记录任务状态、上游错误、待领取任务数和最早可领取时间。API 日志记录服务端异常。运行 `python -m app.retention` 只读查看回收候选。家庭解散后的历史数据保留 30 天，未引用图片从进入回收候选状态起保留 7 天。核对候选清单及恢复演练后，可在目标环境为 Worker 设置 `RETENTION_DELETE_ENABLED=true` 启用实际清理。
- 邀请码容量监控：定期执行 `SELECT COUNT(*) FROM invites;`（邀请码全局唯一不复用）。累计达到 30 万条时告警并评估；达到 50 万条前必须按下文扩到 8 位或采取其他扩容方案，详见 [邀请码容量评估](成果物/development-tasks/opt-b9-invite-code-evaluation.md)。

对外发布以 [P4 阶段验收](成果物/development-tasks/p4-wechat-and-release.md)和[实施方案发布门槛](成果物/miniprogram-implementation-plan.md)的实测结果为准。
