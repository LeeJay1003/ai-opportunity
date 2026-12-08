# 本地开发环境说明

> 本文件由 WorkBuddy 在迁移时创建，与线上服务器无关。

## 一、快速启动

```bash
cd /Users/lee/WorkBuddy/2026-12-08-18-29-06/project/ai-opportunity
./.venv/bin/python run_local.py 5055
```

浏览器打开 http://127.0.0.1:5055

## 二、测试账号

| 账号 | 角色 | 初始密码 |
|---|---|---|
| admin | 市公司管理员 | LocalDev2026abc |
| liyang / jintan / wujin / xinbei / tianning / zhonglou / jingkai / zhanke | 区县管理员 | LocalDev2026abc |

首次登录会强制修改密码（至少 12 位，含字母和数字）。

## 三、本地配置说明

- `.env.local` —— 本地专用配置，**不要提交到 Git**
- 本地数据库：`localdata/opportunities.db`（空库，含 9 个账号 + 网格种子数据）
- 上传目录：`localdata/uploads/`
- APP_ENV 必须是 `staging` 或 `test`，否则应用拒绝自动建库（这是安全设计，防止误碰正式库）

## 四、和线上的区别

| 项目 | 本地 | 线上 |
|---|---|---|
| 数据库 | 空库，自建 | `/opt/ai-opportunity/data/opportunities.db` 真实数据 |
| 端口 | 5055 | Nginx → Gunicorn 127.0.0.1:8000 |
| 域名 | 127.0.0.1 | https://czyd.online |
| 环境 | staging | production |

**本地的任何改动都不会影响线上。**

## 五、常用操作

```bash
# 装依赖（已在 .venv 里装好）
./.venv/bin/pip install -r requirements.txt

# 跑回归测试
./.venv/bin/python -m pytest tests/ -q

# 专项验证
./.venv/bin/python verify_dashboard_release.py

# 重置本地数据库（只会删本地空库，安全）
rm -f localdata/opportunities.db* && ./.venv/bin/python run_local.py 5055

# 登录后截图（调试界面用）
# 见工作区根目录 cdp_shot.py
```

## 六、改代码的注意点

1. **数据库结构变更**：改 `db_migrations.py`，新增版本号（当前到 v7）。禁止直接改表。
2. **权限**：服务端执行，`opportunity_scope()` 和 `accessible_opportunity()` 是核心。
3. **前端**：改 `static/*.js` / `static/*.css` 后浏览器强刷即可，无构建步骤。
4. **模板**：`templates/*.html`，Jinja 服务端渲染。
5. 改完记得把决策追加到 `docs/workbuddy/04_ACCEPTANCE_AND_BACKLOG.md`。

## 七、安全红线

- 不要用线上数据库覆盖本地，也不要反过来
- 不要把 `.env.local`、`.venv`、`localdata/` 提交到 Git
- 发布到线上必须走 `deploy/` 里的脚本，且先备份
