# 运维、安全与发布手册

> 以下是 2026-10-06 的只读核对快照，后续执行前必须重新确认。文档不保存任何密码、私钥内容或环境变量值。

## 1. 环境

| 项目 | 正式环境 | 测试环境 |
|---|---|---|
| 目录 | `/opt/ai-opportunity` | `/opt/ai-opportunity-staging` |
| 服务 | `ai-opportunity` | `ai-opportunity-staging` |
| Gunicorn | `127.0.0.1:8000` | `127.0.0.1:8001` |
| Workers | 2 workers / 4 threads / timeout 60 | 2 workers / timeout 90 |
| 数据库 | `/opt/ai-opportunity/data/opportunities.db` | 使用测试环境自己的数据库 |

正式站点：`https://czyd.online`。Nginx 1.24 (Ubuntu) 终止 TLS 并反向代理到 8000。

TLS 证书在核对时覆盖 `czyd.online` 和 `www.czyd.online`，到期日 2026-12-02；证书会变化，接手后请检查自动续期状态。

## 2. 当前数据快照

2026-10-06 核对时：

| 表/资源 | 数量 |
|---|---:|
| organizations | 9 |
| grids | 78 |
| users | 92 |
| opportunities | 47 |
| weekly_updates | 49 |
| visits | 15 |
| audit_logs | 704 |
| record_versions | 126 |
| excellent_cases | 41 |
| ecosystem_partners | 16 |
| standard_products | 18 |

SQLite schema version 为 4，`integrity_check` 返回 `ok`。这些数字只用于接手时发现异常，不是固定业务指标。

## 3. 环境变量

正式 `.env` 当前只需要/使用以下键名：

- `APP_ENV`
- `COOKIE_SECURE`
- `DATABASE_PATH`
- `INITIAL_PASSWORDS_JSON`
- `SECRET_KEY`

真实值不得写入本文档、代码仓库或聊天。参考根目录 `.env.example`。

## 4. Nginx 关键要求

- HTTP 跳转 HTTPS。
- `www.czyd.online` 跳转主域名。
- `client_max_body_size 205m`，与应用 200MB 产品附件总量留有协议开销空间。
- 开启 gzip。
- 反向代理到 `127.0.0.1:8000`。
- 保持 HSTS、`X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`、Referrer-Policy 和 Permissions-Policy。

修改上传限制时必须同时核对：浏览器表单提示、Flask 限制、业务合计校验和 Nginx 上限。

## 5. 自动备份

定时器：

- 每天 02:30 运行备份，随机延迟最多 10 分钟。
- 每周日 03:30 运行恢复验证，随机延迟最多 5 分钟。

备份源：

- `/opt/ai-opportunity/data/opportunities.db`
- `/opt/ai-opportunity/data/uploads`

备份目录：

- `/opt/ai-opportunity/backups/daily`
- `/opt/ai-opportunity/backups/weekly`
- `/opt/ai-opportunity/backups/monthly`

保留策略：

- daily：7 天。
- weekly：35 天，约覆盖 30 天需求。
- monthly：400 天。

脚本使用 SQLite `.backup` 生成一致性副本，随后执行完整性检查，并单独打包上传目录。周日生成周备份，每月 1 日生成月备份。

核对时最近一次日备份：2026-10-06 02:39，成功。  
最近一次自动恢复验证：2026-10-04，成功，验证库包含 47 条商机。

## 6. 恢复验证

恢复验证应做到：

1. 复制最近一份日备份到临时目录。
2. 执行 SQLite `integrity_check`。
3. 检查必要业务表存在。
4. 在事务中做写入探测并回滚，验证数据库不仅能读。
5. 输出关键业务数量并记录日志。
6. 临时验证失败不能覆盖正式数据库。

每季度建议人工做一次“新服务器/隔离目录恢复演练”，同时恢复附件，并记录耗时和缺失项。

## 7. 安全发布流程

### 发布前

1. 只读检查服务、磁盘、数据库完整性和最近备份。
2. 额外执行一次数据库与上传目录备份。
3. 在测试环境部署同一代码。
4. 运行单元测试和专项验证。
5. 用市公司、区县、网格三类测试账号做权限回归。

### 正式发布

1. 只同步代码和静态资源，排除 `.env`、`data/`、`backups/`、日志和缓存。
2. 不运行初始化数据库命令。
3. 重启 `ai-opportunity` 服务，让迁移在保护逻辑下执行。
4. 检查服务状态和错误日志。
5. 检查 HTTPS 首页、登录及关键业务页面。

### 发布后冒烟

- 登录成功，失败锁定逻辑正常。
- 首页立即展示，无需滚动触发。
- 首页地图、图表和全市汇总正常。
- 区县/网格无法打开越权明细。
- 新增/编辑商机，周进展和拜访正常。
- 暂缓/失效/已签约规则正常。
- CSV 导出正常，不出现 502。
- 2MB 小附件和接近 50MB 的单附件均按规则处理。
- 单次合计超过 200MB 时在应用层给出友好提示，而不是 Nginx 白屏。

## 8. SSH 与密钥

本机曾使用 SSH 私钥路径：`/Users/lee/.ssh/ai_platform_deploy_ed25519`。只记录路径用于定位，不得读取、复制、上传或写入文档内容。WorkBuddy 若需要远程操作，应由用户通过其安全连接方式单独授权。

不要在交接文件中保存服务器密码、账号密码、`SECRET_KEY` 或 `INITIAL_PASSWORDS_JSON`。

## 9. 故障定位速查

### 502 Bad Gateway

优先检查 Gunicorn 服务是否运行、8000 是否监听、应用启动是否因迁移/数据库保护失败、Nginx error log 和应用日志。

### 413 Request Entity Too Large

依次检查 Nginx `client_max_body_size`、Flask `MAX_CONTENT_LENGTH`、产品表单合计大小校验和是否加载了正确的域名配置。2MB 文件也报 413 通常意味着生效的 Nginx server block 仍是默认小上限或配置未 reload。

### 首页空白，滚动后才出现

检查入场动画是否把卡片初始设为透明、IntersectionObserver 是否触发，以及 1.5 秒安全 reveal 是否仍存在。内容必须在动画脚本失败时默认可见。

### 首页 0/0 显示 100%

完成率分母为 0 时显式返回 0；同时验证模板和 JS 没有用 `value || 100` 一类兜底。

