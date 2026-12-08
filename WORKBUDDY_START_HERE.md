# AI商机管理平台 — WorkBuddy 接手入口

> 更新日期：2026-10-06（Asia/Shanghai）  
> 项目域名：https://czyd.online  
> 本文是后续开发的首要入口。开始任何修改前，请完整阅读本文件、`WORKBUDDY_BOOTSTRAP_PROMPT.md` 及 `docs/workbuddy/` 下的全部文档。

## 1. 项目目标

这是一个面向市公司、区县管理员和网格管理员的 AI 商机经营管理平台，核心目标是把商机、周进展、拜访记录、经营看板、标准产品、优秀案例和生态伙伴统一管理，并形成可追踪、可复盘、分级授权的经营闭环。

当前产品名称统一为 **AI商机管理平台**。页面和文档中不得重新加入“中国移动”“常州移动”字样或中国移动 Logo。可以使用常州地图和青果巷、文化广场、市政府大楼、传媒大厦、红梅公园、天宁寺、奥体中心等常州城市元素。

## 2. WorkBuddy 接手步骤

1. 将整个项目目录交给 WorkBuddy，而不是只复制单个文件。
2. 在 WorkBuddy 中首先发送：

   > 请先完整阅读 WORKBUDDY_START_HERE.md、WORKBUDDY_BOOTSTRAP_PROMPT.md，以及 docs/workbuddy/ 下全部文档。把这些文档视为本项目现行需求、协作偏好和技术约束。不要直接修改正式环境，先说明你准备修改的文件、数据影响和验证方法。

3. 让 WorkBuddy 阅读以下文件理解实现：
   - `app.py`
   - `db_migrations.py`
   - `resources.py`
   - `upload_security.py`
   - `templates/`
   - `static/platform.js`
   - `static/dashboard-charts.js`
   - `static/style.css`
   - `tests/`
4. 新功能先在测试环境验证，再发布正式站点。
5. 每次修改后同步更新 `docs/workbuddy/04_ACCEPTANCE_AND_BACKLOG.md`，避免上下文再次丢失。

## 3. 文档索引

| 文件 | 用途 |
|---|---|
| `docs/workbuddy/01_CONVERSATION_DECISIONS.md` | 历史对话中所有重要需求、变更和最终决策 |
| `docs/workbuddy/02_CODE_ARCHITECTURE.md` | 代码结构、请求流程、权限、数据和业务逻辑 |
| `docs/workbuddy/03_OPERATIONS_SECURITY.md` | 正式/测试环境、Nginx、备份、恢复和安全约束 |
| `docs/workbuddy/04_ACCEPTANCE_AND_BACKLOG.md` | 当前验收基线、回归清单、后续待办记录方式 |
| `docs/workbuddy/05_USER_PREFERENCES.md` | 用户的沟通方式、审美倾向、操作偏好和决策习惯 |
| `docs/workbuddy/06_COLLABORATION_PLAYBOOK.md` | 从需求理解、设计预览、开发、测试到后台发布的固定流程 |
| `docs/workbuddy/07_UI_DESIGN_SYSTEM.md` | 当前网站视觉语言、动画尺度、响应式与兼容性要求 |
| `WORKBUDDY_BOOTSTRAP_PROMPT.md` | 每次开启新会话时可直接交给 WorkBuddy 的主提示词 |
| `.env.example` | 环境变量名示例，不含任何真实密钥或密码 |

## 4. 不可违反的规则

- 不得初始化、覆盖或删除正式数据库。
- 数据库结构变更必须通过 `db_migrations.py` 迁移，禁止在发布时重建数据库。
- 不得把 `.env`、数据库、备份、上传文件、SSH 私钥提交到代码包或聊天。
- 不得在正式环境直接试错；先在 staging 验证。
- 不得放宽服务端数据权限。前端“不可点击”不是安全边界，服务端仍必须校验组织和网格范围。
- 删除商机是软删除；市公司和对应区县管理员可在回收站恢复。
- 暂缓、失效商机从正常台账和经营统计中剥离；已签约不再要求周进展或拜访反馈。
- 首页汇总数据和非敏感名称/日期可供所有账号查看，但无权用户不能查看其他区县或网格商机明细。
- 上传限制：单文件不超过 50MB；单次产品提交全部附件合计不超过 200MB；视频使用外部链接。
- 任何线上发布前先备份数据库与上传目录，并确认服务、首页、登录和关键操作正常。

## 5. 关于“全部聊天历史”

WorkBuddy 无法自动读取 Codex 内部的完整原始聊天。本交接包把历史对话中的需求、纠正、取舍和最终规则转写为结构化知识库；对后续开发而言，应以这里记录的 **现行结论** 为准，而不是机械重放曾被撤回的旧方案。

原始聊天如需审计，应由用户在 Codex 中另行保留或导出；其中可能包含手机号、服务器信息和操作痕迹，不建议整段复制给外部工具。本文档已主动避免记录密码、密钥和完整个人手机号。

## 6. 当前技术概览

- 后端：Flask 3.1.2 + Gunicorn 23
- 数据库：SQLite（WAL），迁移版本 4
- 前端：Jinja 模板 + 原生 JavaScript/CSS
- 文件处理：Pillow、pikepdf；受保护文件下载
- 正式服务：Gunicorn `127.0.0.1:8000`，Nginx HTTPS 反向代理
- 测试服务：Gunicorn `127.0.0.1:8001`
- 正式数据库：`/opt/ai-opportunity/data/opportunities.db`
- 正式项目：`/opt/ai-opportunity`
- 测试项目：`/opt/ai-opportunity-staging`

服务器状态属于 2026-10-06 的核对快照，后续接手时应先做只读复核。
