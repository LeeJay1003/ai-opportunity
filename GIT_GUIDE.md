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
| 最新提交 | `0bbc473` |
| 文件数 | 231 |
| 仓库大小 | 约 31 MB |

已确认**未上传**：`.env.local`、`localdata/`、`.venv/`、`work/`

---

## 常见故障排查

### 症状：`git push` 没有任何输出，但 `git status` 一直显示 `[ahead 1]`

**这不是 push 失败，是网络代理间歇性抽风。** 本机所有 HTTP 流量走了本地代理
`127.0.0.1:54470`，该代理偶发 `CONNECT tunnel failed, response 502`。
git 在代理层静默失败时会以退出码 0 结束，不打印任何错误 —— 极具迷惑性。

**判断步骤（按顺序）：**

1. 先看本地记录的远程指针是否已经动了：

```bash
git log --oneline -1
git rev-parse origin/main
```

两者 SHA 相同 → 其实已经推上去了，`[ahead 1]` 只是显示缓存，执行 `git fetch` 后自动消失。

2. 远程是否真收到了？用 GitHub 网站或 API 复核（最可靠）：

```bash
git ls-remote --heads origin
```

3. 想看真实报错（macOS 上别用 `cat -A`，没有这个选项）：

```bash
GIT_TERMINAL_PROMPT=0 GIT_TRACE=1 git push origin main > /tmp/o.txt 2> /tmp/e.txt
echo "EXIT: $?"; cat /tmp/e.txt
```

**修复办法：**

```bash
# 方案一：绕过代理直连（代理抽风时最有效）
env -u http_proxy -u https_proxy -u HTTP_PROXY -u HTTPS_PROXY \
    git push origin main

# 方案二：先 fetch 刷新远程指针，再推
git fetch origin && git push origin main

# 方案三：多试几次（间歇性故障，通常重试就好）
```

### 症状：`fatal: could not read Username`

钥匙串里的凭据失效或没存住。重新用 PAT 推一次，成功后 macOS 会自动存进钥匙串：

```bash
git push https://LeeJay1003:<TOKEN>@github.com/LeeJay1003/ai-opportunity.git main
```

### 症状：`Password authentication is not supported`

你输的是 GitHub **账号密码**。GitHub 自 2021 年 8 月起彻底废弃密码认证，
必须换成 PAT（见上文「认证方式说明」）。

### 症状：`CONNECT tunnel failed, response 502`

代理服务器的问题，与 GitHub、与凭据都无关。直接走上面「方案一」绕过代理。
