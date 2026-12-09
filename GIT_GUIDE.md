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

## 六、远程仓库（已配置）

**GitHub 私有仓库**：https://github.com/LeeJay1003/ai-opportunity

已设置 `main` 跟踪 `origin/main`，日常推送直接用：

```bash
git push
```

### 认证方式说明

GitHub **不接受账号密码**做 git 推送，必须用 Personal Access Token（PAT）：

1. 打开 https://github.com/settings/tokens/new
2. Note 填 `workbuddy-push`，Expiration 选 90 天
3. Scopes 只勾 **`repo`**（父级那一个，子项不用单独勾）
4. 点 Generate token，复制以 `ghp_` 开头的串（**只显示一次**）

推送时用它当密码：

```bash
git push https://LeeJay1003:你的TOKEN@github.com/LeeJay1003/ai-opportunity.git main
```

> 输错密码不会有提示，但会报 `Password authentication is not supported`。
> token 会残留在 shell 历史里，用完执行 `history -c` 或关掉终端窗口。

### 已验证的推送状态

| 项目 | 值 |
|---|---|
| 远程地址 | https://github.com/LeeJay1003/ai-opportunity |
| 分支 | main（已跟踪 origin/main） |
| 最新提交 | `d22267b` |
| 文件数 | 231 |
| 仓库大小 | 约 31 MB |

已确认**未上传**：`.env.local`、`localdata/`、`.venv/`、`work/`
