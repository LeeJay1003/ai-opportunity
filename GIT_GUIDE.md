# Git 使用备忘

> 本仓库为 AI商机管理平台 的版本控制起点，2026-12-08 建立。

## 一、日常三条命令

```bash
cd /Users/lee/WorkBuddy/2026-12-08-18-29-06/project/ai-opportunity

git status              # 看改了哪些文件
git add -A              # 把改动暂存
git commit -m "说明改了什么"   # 存一个版本
```

## 二、改错了怎么办

```bash
# 改坏了某个文件，还没提交 —— 丢弃改动，回到上次提交
git checkout -- app.py

# 已经 add 了，想撤回暂存区
git restore --staged app.py

# 想看某个文件改了什么
git diff app.py

# 想看历史提交
git log --oneline

# 回到某个历史版本（看清 commit 号，先备份！）
git show 5549f81:app.py > /tmp/app_old.py   # 安全：只导出不覆盖
```

## 三、当前提交

| 项 | 值 |
|---|---|
| 分支 | main |
| 首个提交 | `5549f81` chore: 初始化版本控制，导入 Codex 期间完整代码基线 |
| 文件数 | 230 |
| 代码行 | 21,243 |

## 四、哪些东西不进 Git

已在 `.gitignore` 排除，避免泄漏和膨胀：

- `.env.local` —— 本地密钥和密码
- `localdata/` —— 本地数据库
- `.venv/` —— Python 虚拟环境（63MB）
- `work/` —— 渲染中间产物（24MB 图片视频）
- `*.db` / `*.key` / `*.pem` / `id_rsa*` —— 数据和密钥

## 五、special note：support-desk-draft

这个子目录原本是个独立的 Git 仓库（有自己 1 条提交），直接放进主仓库会变成"空壳子模块"。

**处理方式**：已把它自己的 `.git` 目录改名为 `_git_history_backup`，作为普通文件并入主仓库。
它的原始 Git 历史另存一份在：
`/Users/lee/WorkBuddy/2026-12-08-18-29-06/backups/support-desk-draft-git-20261208.tar.gz`

如果以后要单独维护它，可以从备份恢复。

## 六、要不要推到远端？

现在只是本地仓库，代码还没上云。如果需要多人协作或异地备份，可以：

- **GitHub 私有仓库**（推荐，隔离好）：我可以帮你建
- **公司内网 Git 服务**：需要你的地址和账号
- **暂不推送**：本地够用，但建议定期把整个目录备份到移动硬盘

⚠️ 推之前请确认：仓库里没有真实数据库、密码、服务器信息。
