# 钉钉结算跟进平台：手机适配与部署手册

版本 **2.6.0** · 2026-12-09

本模块用于接入已有网站“钉钉 DingTalk”栏目，沿用网站登录。当前交付包含程序、Windows演示、Docker/Python部署文件、嵌入与SSO示例；尚未连接原网站菜单、真实登录接口或服务器。交给部署智能体时，请首先阅读根目录 **DEPLOYMENT-AGENT.md**。

## 1. 选择交付包

| 文件 | 用途 |
| --- | --- |
| DingTalk-Settlement-Deploy.zip | 交给部署智能体；含应用源码、部署配置、接入示例、测试和交接说明，无Windows运行时 |
| DingTalk-Settlement-Windows.zip | Windows本机演示，含便携Python，解压双击启动演示.cmd |
| DingTalk-Settlement-Source.zip | 完整可修改源码，与部署包业务代码一致 |
| DingTalk-Settlement-Deployment.md | 本手册，包内名称为DEPLOYMENT.md |

运行需要Python 3.13+标准库或Docker，无pip运行依赖；Node仅用于前端开发测试和Node主网站签票示例。默认清单来自用户提供的8组、79个区县/网格。交付包不含个人试填订单、正式数据库、`.env`、账户密码或SSO密钥。

可直接复制给部署智能体：

> 请解压部署包，先阅读 DEPLOYMENT-AGENT.md 和 DEPLOYMENT.md，检查我已有网站的技术栈、登录和服务器环境。保留原网站顶部栏与现有功能，新增“钉钉 DingTalk”栏目，以同源子路径嵌入本模块，复用原网站登录。完成手机与桌面适配、权限映射、持久化、备份和回退配置，按交接说明逐项验收，并提供真实访问地址和部署结果。环境中无法确定的信息请说明缺口，不要自行假设；不要覆盖原有业务数据库，不要将演示模式作为正式入口。

## 2. 本机演示与手机布局

完整解压Windows包到可写目录，双击 `启动演示.cmd`，保留运行窗口。浏览器自动打开后选演示角色。默认 `http://127.0.0.1:3010/`，占用时启动器显示实际空闲端口。关闭窗口或Ctrl+C停止，重启保留 `data/demo.sqlite3`。

本机演示只监听127.0.0.1，手机不能通过该地址访问电脑。手机使用最终部署的网站HTTPS地址；不要公开本机演示登录入口。地址后加 `?embed=1` 可查看嵌入模式。

本次手机适配：760px及以下顶部导航排成两列；宽台账变卡片，保留全部字段、登记/状态更新时间和三项操作；表单单列，输入文字16px、按钮至少44px高；弹窗内容单独滚动，顶部与操作区保留；处理动态视口、安全区域及横屏。图表与统计表在各自区域左右滑动，区县仍在横坐标；统计统一按产品件数。电脑保持宽表格。

Safari/Chrome及钉钉、微信内置浏览器的键盘、文件选择和下载方式存在差异，需在实际手机验收。电脑窄屏/DOM检查不能替代真机验收。

## 3. 接入结构与文件位置

| 项目 | 默认方案 |
| --- | --- |
| 网站来源 | https://www.example.com（替换为实际域名） |
| 模块路径 | /settlement/ |
| 栏目内iframe | /settlement/?embed=1 |
| 后端服务 | 独立进程/容器；宿主机回环端口3010 |
| 正式数据 | data/settlement.sqlite3，容器内/app/data/settlement.sqlite3 |
| 主网站签票接口 | POST /api/settlement-ticket |
| 主代码 | app/server.py、public/index.html |
| 部署配置 | compose.yaml、Dockerfile、deploy/ |
| 登录和嵌入示例 | examples/sso-ticket.mjs、website-entry.js、embed-panel.html |

`?embed=1` 隐藏模块重复品牌与日期栏，保留上方四项功能导航；`?embed=0`独立展示，不带参数自动识别iframe。参数只控制界面，不代替权限。

主网站head须有 `width=device-width,initial-scale=1` 的viewport；父容器使用响应式宽度和min-width:0，iframe宽度100%，不能固定为1440px。示例以100dvh减主网站顶部实际高度，设置 `--platform-header-height` 为实际占用高度；也可接入主网站flex剩余高度。手机原网站自身固定桌面宽度时，子模块无法独自修正父页面缩放。

## 4. Docker首次部署

示例假设现有Nginx在宿主机运行，3010可用，固定Compose项目名为 `dingtalk-settlement`。已有部署必须沿用原项目名和数据卷，不因更换目录名连接新卷。由部署智能体先核对实际环境。

解压部署包，进入包含compose.yaml的根目录：

```bash
python3 tools/check_package.py
python3 tools/init_config.py --origin https://www.example.com --base-path /settlement/
docker compose -p dingtalk-settlement config --quiet
docker compose -p dingtalk-settlement up -d --build
docker compose -p dingtalk-settlement ps
curl -fsS http://127.0.0.1:3010/settlement/api/health
```

首次配置生成器在已有 `.env` 时停止；升级保留原配置和密钥。仅有Docker时可先生成配置：

```bash
docker run --rm -v "$PWD:/work" -w /work python:3.13-slim python tools/init_config.py --origin https://www.example.com --base-path /settlement/
```

check_package只验证交付文件哈希，不读取/写入业务库或.env，不代表网站已部署。定制修改后的文件与原清单不同是预期现象，应另保留变更记录。`config --quiet`检查配置且不把密钥渲染到输出。

| 配置 | 要求 |
| --- | --- |
| APP_PUBLIC_ORIGIN | 现有外部HTTPS来源，只含协议、域名与可选端口，不含路径 |
| APP_BASE_PATH | /settlement/，以/结尾 |
| APP_HOST / APP_PORT | 原生运行监听地址与端口；Compose内部覆盖为0.0.0.0:3010 |
| APP_DATA_DIR | 原生默认程序内data，Compose为/app/data |
| SSO_SHARED_SECRET | 至少32字符，与主网站后端一致；不放到前端或URL |

health应返回ok:true、version:2.6.0、demo:false。Compose仅映射宿主机回环地址，使用独立data/backups持久卷和健康检查。若宿主机3010占用，改成例如 `127.0.0.1:3011:3010`，同时改代理上游和宿主机检查端口；容器内部3010不变。

### 合并原网站反向代理

将 deploy/nginx-location.conf 中的location合并到原网站HTTPS server，不替换完整站点：

```nginx
location = /settlement { return 308 /settlement/; }
location ^~ /settlement/ {
    proxy_pass http://127.0.0.1:3010;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_read_timeout 60s;
    proxy_send_timeout 60s;
    client_max_body_size 12m;
}
```

proxy_pass后不加尾部/，保留完整/settlement/前缀，与APP_BASE_PATH一致。`sudo nginx -t`通过后再 `sudo nginx -s reload`，检查网站HTTPS下的 `/settlement/api/health`。

Nginx在另一个容器内时，127.0.0.1是Nginx自己；需加入共享网络，将upstream改为 http://settlement:3010。Apache/IIS/宝塔按原站实际代理实现相同路径转发，不为此覆盖原网站服务器配置。

## 5. 复用网站登录与嵌入

1. 主网站后端增加POST /api/settlement-ticket，使用原登录中间件、栏目授权和CSRF规则。
2. 从可信已认证用户对象取ID、姓名及角色，签发60秒一次性凭证并禁止缓存。Node参考examples/sso-ticket.mjs，其他语言按相同协议实现。
3. 原站前端执行examples/website-entry.js，先取凭证，再POST模块api/sso/exchange。
4. 成功设置模块会话后才加载iframe，栏目参考examples/embed-panel.html。

`openSettlementModule` 支持 iframe、basePath、ticketEndpoint、ticketHeaders 参数，最后一项可传主网站现有CSRF请求头。若更换模块路径，同步环境配置、代理、前端入口。Cookie路径由模块按APP_BASE_PATH生成。密钥只在两端后端持有，不回显在部署报告。

凭证：`base64url(payload_json).base64url(HMAC_SHA256(secret_utf8, encoded_payload_ascii))`，去掉Base64填充；密钥为原始字符串，不再次Base64解码。

| 字段 | 要求 |
| --- | --- |
| sub | 网站稳定用户ID，字符串 |
| name | 显示名称 |
| role | admin / operator / viewer，由网站后端授权映射 |
| aud | 固定dingtalk-settlement |
| iat / exp | Unix秒，建议60秒有效，服务器校时 |
| jti | 每次唯一随机UUID，不复用 |

模块会话最长8小时。主网站退出时先GET模块api/session取CSRF，再POST模块api/logout同步清除会话，然后走原站退出；换用户重新交换凭证。即时撤权用服务端 `tools/manage.py revoke-user --db /app/data/settlement.sqlite3 --user-id 用户ID`。角色从服务器可信授权映射，不接受浏览器自报角色；没有栏目授权的用户由主网站返回403。

同源iframe保留frame-ancestors 'self'；主网站CSP允许自身frame、connect和入口脚本。不要给模块响应另加X-Frame-Options:DENY。示例内联激活函数按原站CSP迁入JS或使用原nonce策略。跨域嵌入没有默认开放，优先通过代理变成同源。

## 6. 角色与业务数据

| 角色 | 功能 |
| --- | --- |
| admin | 全部业务、维护默认产品/价格/网格、全局日志 |
| operator | 查询/导出、登记/导入、编辑/更新进度；不能维护默认数据 |
| viewer | 只读查询/导出、逐条操作记录 |

当前所有人共享同一业务团队台账，未按区县/客户经理隔离。需要部门范围时须增加服务端授权过滤，统计与导出一并调整。同一记录使用修订号校验，批量写入原子化；冲突或错误整批不提交。

历史导入模板14列严格校验，支持重复内容独立导入、四种进度、历史业务日期留空、默认区县网格下拉与错误报告下载。数量×默认单价自动算金额，可手改。产品新增、清价、删除、同名恢复持久化；旧订单金额和记录保留。

统计按产品件数累计四阶段，图表/明细/导出同口径，不提供订购笔数切换。系统登记/状态更新时间与业务日期分别记录，北京时间精确到秒；旧版未留存的状态时间不伪造。操作历史与记录原子保存。

批量最多20,000条，请求体最多12MB。正式库初始无订购，demo.sqlite3与settlement.sqlite3不混用；演示试填内容不会自动转为正式业务。已维护的区县网格、默认价格和deletedProducts需在升级时保留。

## 7. 备份、升级、恢复与回退

已有正式库先在线备份，每次使用新的输出文件名：

```bash
docker compose -p dingtalk-settlement exec settlement python tools/manage.py backup --db /app/data/settlement.sqlite3 --output /app/backups/settlement-20261209-before-upgrade.sqlite3
```

使用SQLite在线备份接口并校验完整性，定期将备份另存到服务器外；不要只复制运行中的单个sqlite文件而遗漏WAL。Windows演示备份：

```powershell
runtime\python.exe tools\manage.py backup --db data\demo.sqlite3 --output backups\demo-before-upgrade.sqlite3
```

升级先保留旧版本/镜像、原网站代码和代理备份，然后备份模块库。替换代码后用相同项目名重新构建：

```bash
docker compose -p dingtalk-settlement up -d --build
```

保留.env、密钥及原数据卷；不要执行docker compose down -v。不能因目录或项目名变化误接新卷。升级后核对记录数、金额、产品、区县网格与操作历史。

恢复前停服务并确定没有其他进程访问库。restore检查完整性、版本，为现有库留恢复前备份并注销会话；仍有WAL/SHM时会拒绝：

```bash
docker compose -p dingtalk-settlement stop settlement
docker compose -p dingtalk-settlement run --rm settlement python tools/manage.py restore --db /app/data/settlement.sqlite3 --input /app/backups/settlement-20261209-before-upgrade.sqlite3 --confirm
docker compose -p dingtalk-settlement up -d
```

若需版本回退，还原保留的旧代码/镜像和代理配置，按兼容性决定是否恢复数据库，不能只回退前端。恢复后从主网站重新进入。旧库自动补齐已有操作历史表，不重置记录或价格。

本地Windows release目录已同步新版；关闭旧运行窗口，重新双击启动演示.cmd，Ctrl+F5。换新解压目录时先正常停止旧服务，再保留/复制原data目录，勿覆盖原用户数据。

## 8. 不使用Docker

Python3.13+环境生成.env后执行 `python3 app/server.py`，不要加--demo。Linux参考deploy/settlement.service，按实际安装位置调整专用用户、Python路径和data/backups写权限；Windows使用原网站既有服务管理方式。均由原网站HTTPS反向代理对外提供。

当前后端为Python标准库HTTP服务，适合内部小规模接入起点。SQLite采用单服务进程和持久存储；不要给同一个库开多副本，大型并发/多实例需另评估架构。

## 9. 验收与排错

完整逐项验收见DEPLOYMENT-AGENT.md。检查桌面/手机四页、表单、键盘与弹窗、导入/错误下载、筛选导出、跟进与操作记录；三角色权限与未授权访问；重启持久化、备份与恢复；原网站其他栏目不受影响。

| 现象 | 检查 |
| --- | --- |
| 502 | 后端进程与端口，代理是否位于另一容器 |
| 页面/API 404 | APP_BASE_PATH、location与proxy_pass是否保留同一前缀 |
| SSO 401 | 原网站会话、相同密钥、aud、校时、过期或复用jti；不打印票据 |
| 写入403 | 角色、Origin与PUBLIC_ORIGIN、CSRF和X-Requested-With |
| iframe空白 | 同源、CSP、额外DENY头或sandbox限制 |
| 手机缩小桌面 | 原网站viewport、固定宽父容器、iframe宽度 |
| 手机弹窗不可提交 | 父栏目剩余高度、动态视口、实际浏览器键盘 |
| 更新未显示 | 旧进程、启动目录、health版本、强刷及站点缓存 |
| 数据不见 | 是否混用demo/正式库，data路径、Compose项目名/卷 |

交付验证结果见VALIDATION.md。本机Docker引擎未启动，本次未构建/运行Docker镜像，未访问原网站；后续部署智能体须完成真实环境的容器、SSO、HTTPS和手机真机验收。

## 官方参考

- [Nginx proxy_pass路径规则](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_pass)
- [Docker Compose项目名](https://docs.docker.com/compose/how-tos/project-name/)
- [MDN移动端viewport](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/meta/name/viewport)
- [Python SQLite备份接口](https://docs.python.org/3/library/sqlite3.html#sqlite3.Connection.backup)
