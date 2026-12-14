# 给部署智能体的任务说明（2.6.0）

请把本目录中的“钉钉结算跟进平台”接入用户已有网站的 **钉钉 DingTalk** 栏目。先阅读本文件和 DEPLOYMENT.md，再检查已有网站代码与服务器环境，实施适合该网站的接入。此包是可独立运行的业务模块；尚未连接真实网站的菜单、登录或服务器。

## 目标与现状

| 项目 | 当前交付与接入要求 |
| --- | --- |
| 版本 | 2.6.0；Python 3.13+ 标准库，无 pip 运行依赖 |
| 首选接入 | 现有域名 `/settlement/` 同源子路径，栏目内 iframe `/settlement/?embed=1` |
| 原网站 | 技术栈、登录接口、服务器情况尚未提供，请在可访问的实际环境中检查 |
| 原网站菜单 | 新增“钉钉 DingTalk”，保留其他栏目、原有顶部栏与登录体系 |
| 模块导航 | 顶部：结算工作台、异常跟进、数据统计、默认数据管理 |
| 手机端 | 760px 及以下台账卡片、两列功能导航、单列表单、可滑动统计图表；依据 iframe 自身宽度响应 |
| 登录 | 必须复用现有网站登录；后端签发一次性 HMAC 凭证，浏览器交换模块会话 |
| 权限 | admin / operator / viewer；当前按同一业务团队共享数据，未按区县或个人隔离 |
| 数据 | SQLite，正式 `settlement.sqlite3`；演示 `demo.sqlite3`；两库不可混用 |
| 默认清单 | 用户提供的8组、79个区县/网格；产品及价格由管理员维护 |
| 交付范围 | 不含真实订单、账户密码、SSO密钥或 `.env`；需要保留的演示试填订单不自动迁移到正式库 |

## 1. 先确认实际环境

检查已有网站工程入口、前后端语言/框架、运行方式、当前域名与HTTPS、登录/退出中间件、服务器权限、反向代理所在位置、已有端口及部署目录。按实际代码确定如何新增菜单和后端凭证接口。若无法从环境获得域名、登录中间件或部署权限，说明具体缺口并向用户询问；不要猜测服务器或网站账号。

先保存已有网站代码、数据库和代理配置的可恢复备份，记录原始健康状态。为模块使用独立目录和服务，仅新增所需路由与菜单。若 `/settlement/` 或3010已占用，选择空闲路径/宿主端口并同步各处配置，不占用其他服务。

## 2. 校验本包，选择运行方式

解压部署包或源码包，进入包含 `app/`、`public/`、`compose.yaml` 的根目录：

```bash
python3 tools/check_package.py
python3 -m unittest discover -s tests -p test_server.py
```

有 Node.js 开发环境时再运行前端测试：

```bash
node --test tests/*.test.mjs
```

Node 仅用于开发测试及 Node 网站签票示例，不是结算模块运行依赖。不要执行根目录外的旧版纯浏览器 demo。Windows 包用于本机演示，线上优先用独立部署包/源码包；不能把 Windows 便携 Python 拷到 Linux 执行。

有 Docker 的服务器可用 compose.yaml；无 Docker 但有 Python 3.13+ 时用原网站的服务管理方式启动 `app/server.py`，Linux systemd 参考 `deploy/settlement.service`。Windows/IIS/Apache/宝塔按实际环境接反向代理，不照搬 Nginx 文件覆盖整站。

首次生成环境配置：

```bash
python3 tools/init_config.py --origin https://实际网站域名 --base-path /settlement/
docker compose up -d --build
curl -fsS http://127.0.0.1:3010/settlement/api/health
```

`.env` 已存在时生成器会停止。升级应复用现有配置和密钥；不重新生成覆盖。密钥原样同步到主网站后端环境，不放到浏览器、URL、提交记录或部署总结中。

如果宿主机3010被占用，只改 Compose 的宿主映射（例如 `127.0.0.1:3011:3010`）和代理 upstream；容器内部端口与健康检查仍用3010。Nginx在容器内时改用共享网络与服务名，见手册。保持固定 Compose 项目名，例如各次部署均使用 `docker compose -p dingtalk-settlement ...`，不要因更换目录名而误连新数据卷；已有部署必须沿用其原项目名和卷。

## 3. 代理与同源登录接入

将 `deploy/nginx-location.conf` 合并到现有站点HTTPS server，保留原网站其他 location。`proxy_pass http://127.0.0.1:3010` 不加尾部 `/`；模块接收完整 `/settlement/` 前缀。若更换子路径，APP_BASE_PATH、代理匹配路径、前端 basePath 及 Cookie Path 必须保持一致（Cookie Path由模块按配置设置）。配置通过代理自带检查后 reload。

主网站后端实现 POST `/api/settlement-ticket`：

- 使用现有登录及CSRF校验，从已认证用户对象读取稳定ID、姓名和业务角色。不得从浏览器提交的ID、姓名、角色生成授权。
- 明确谁可以进入结算模块，未获栏目授权的用户返回403；映射 admin/operator/viewer。`examples/sso-ticket.mjs` 是Node示例，其他语言按手册格式实现HMAC。
- 凭证60秒有效、每次jti唯一、aud固定 `dingtalk-settlement`，返回 `Cache-Control: no-store`，不复用缓存凭证。

复制 `examples/website-entry.js` 到主网站静态资产目录；在菜单内容区参考 `examples/embed-panel.html`。菜单点击后先获取凭证、POST 模块 `api/sso/exchange`，成功后才加载iframe。可配置调用：

```javascript
await openSettlementModule({
  iframe: document.getElementById('dingtalk-settlement-frame'),
  basePath: '/settlement/',
  ticketEndpoint: '/api/settlement-ticket',
  ticketHeaders: { /* 如主网站要求CSRF，在此传入现有会话对应请求头 */ }
});
```

主网站退出时同步模块退出；换账号时清掉旧会话并重新交换凭证。角色撤销可调用服务端管理命令注销会话。8小时模块会话不能作为主网站实时授权检查的替代，撤权/退出需要联调。

## 4. 嵌入与手机布局

主网站head须包含 `<meta name="viewport" content="width=device-width,initial-scale=1">`；手机上主网站内容容器需 `min-width:0;width:100%`，不能保持固定桌面宽度。iframe使用100%宽度，不写1440等固定宽度。

`examples/embed-panel.html` 用100dvh减原网站顶部实际高度；设置 `--platform-header-height` 为顶部栏、二级栏等占用高度总和。若原网站使用 flex 布局，栏目容器可改为 `flex:1;min-height:0`，iframe占满剩余高度。模块内部负责内容滚动；避免把iframe自适应成整页内容高度后又套固定高度滚动容器。

允许同源嵌入，保留模块 `frame-ancestors 'self'` 与 Cookie 限制；主网站CSP按现有策略允许 `frame-src 'self'`、`connect-src 'self'` 和本地入口脚本。不要添加 `X-Frame-Options: DENY` 或给同源iframe加限制脚本/同源权限的 sandbox。若主网站脚本策略不允许内联，请把示例激活函数移入已有JS构建入口，遵守主网站nonce/hash规则。

手机台账自动变卡片，仍可登记、筛选、更新、查看时间与操作记录。图表与统计明细在自己的区域内左右滑动，区县仍在图表横坐标；手机导入通过系统文件选择器选 `.xlsx`/`.csv`，下载与分享方式随浏览器而定。按真实手机的Safari/Chrome和实际使用的微信/钉钉内置浏览器分别验收，不把桌面模拟当真机验收。

## 5. 数据持久化、备份和升级

保留正式数据库卷、backups卷、主网站数据库、`.env` 和密钥。线上正式库初始没有订购记录；默认区县网格可用。若用户另要求迁移某份已有正式库，先核对来源及备份，再迁移完整SQLite库；不要通过重新生成seed或JSON覆盖已维护价格、deletedProducts、业务时间和操作历史。演示试填内容若要投入正式使用，应先让用户确定要迁移哪些业务记录。

部署前后均检查记录数、合计金额、配置版本和区县/网格数量。不要手动改写服务器产生的登记/状态更新时间。运行中的库用 `tools/manage.py backup` 在线备份，不只复制单个sqlite文件而遗漏WAL。

```bash
docker compose exec settlement python tools/manage.py backup --output /app/backups/pre-upgrade-唯一时间戳.sqlite3
```

上述命令仅用于已有正式库；首次上线没有库不需要制造旧库备份。若固定了Compose项目名，每条compose命令加同一个 `-p` 参数。不要执行 `docker compose down -v`。

回退先恢复原网站代码与代理配置，再按备份/旧镜像恢复模块；如需恢复数据库，先停止模块，使用手册的restore命令，重新启动后登录核验。保留升级前版本目录/镜像及备份，记录各自位置。

## 6. 验收后再交付

| 验收项 | 要达到的结果 |
| --- | --- |
| 原网站 | 原有栏目、登录、退出均正常，钉钉菜单可进入/切换回来 |
| 生产模式 | health返回版本2.6.0、demo:false；演示登录接口不可用 |
| 未登录 | 台账API返回401；不能绕过网站凭证直接获得会话 |
| 权限 | 管理员可维护产品，业务员可登记跟进，只读不可写；无栏目权限返回403 |
| 功能 | 登记数量×单价、手改金额、四阶段更新、操作记录、筛选导出、重复历史导入、错误报告下载 |
| 配置 | 区县网格、产品新增/清价/删除/恢复同步；旧订购金额与历史保留 |
| 统计 | 四阶段产品件数，区县在横坐标，明细及导出一致，无订购笔数切换 |
| 手机 | 320/375/390/430宽和横屏；四页不整页横溢，台账卡片，填写键盘弹出后可滚动与提交 |
| 嵌入 | 顶部原站导航保留，模块无左栏，iframe不重复显示品牌，弹窗可关闭 |
| 持久化 | 重启/重新部署后数据保留；备份和隔离恢复演练成功 |

仅在隔离测试库创建验收订单，或者使用用户明确指定的测试数据。不能把接口健康或容器启动等同于整站部署成功。最终报告：实际入口URL、版本、部署目录/进程或Compose项目名、接入的文件、权限映射、数据库卷和备份路径、回退方式、手机/桌面实测结果，以及仍待解决的问题；不回显密钥和凭证。

当前交付包没有代替你完成这些线上验收，也没有访问或改动原网站。
