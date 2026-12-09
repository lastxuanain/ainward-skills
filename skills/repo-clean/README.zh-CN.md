# repo-clean（低心智负担仓库与关联工作区清理）

[English](README.md) | 简体中文

> 面向 PR 合入与并发多 Agent 任务后的确定性脚本化清理流（`v3.1.0`）。通过零第三方依赖的 Python 3 脚本（[`scripts/repo_clean.py`](scripts/repo_clean.py)）一次性完成离线只读扫描、`.env` SHA-256 哈希比对、静置时间判定与 TOCTOU 防漂移执行——**将 100% 确定性安全项归入 `🟢` 一键清理，为 `🟡` 模糊项预打包受限预览供 AI 给出 1 句摘要与 `(推荐：删/留)`**，统一走系统回收站或仓库外安全备份目录，并附 Commit SHA 恢复回执。

## 快速触发

- **全量盘点清理**：`/repo-clean` 或 `"清理仓库"`、`"清理工作区"`、`"清理中间产物"`、`"repo clean"`、`"clean workspace"`、`"cleanup leftovers"`
- **按需定向扫描**：仅要求清理 worktree 或分支（如 `"清理 worktree"`）时自动切换 `--scope git`，仅扫描 `worktree + 本地分支`。
- **运行前提**：需本机具备 `python3`（仅使用标准库，零外部依赖）；缺少 `python3` 时明确报错中止，绝不退回 AI 临场拼凑删除命令。

## 工作方式

```mermaid
flowchart LR
    A["1. repo_clean.py scan（离线只读 + 临时快照）"] --> B["2. 确定性 🟢 分流 + 🟡 预打包摘要给 AI 判读"]
    B --> C["3. 双区极简清单 + 单步决策卡"]
    C -- "确认清理" --> D["4. repo_clean.py clean（TOCTOU 复验 + 回收站/备份 + SHA 回执）"]
    C -- "fetch --prune 后重扫" --> A
```

- **硬保护底线（`scan` 与 `clean` 双重强制）**：仅覆盖当前仓库与 `git worktree list` 关联检出；无条件保护当前活跃、主工作区与 `locked` worktree、`main`/`master`/`develop`/`dev`/`release/*`、远端 `origin` 分支、所有 Git 已跟踪文件、保留工作区内的 `.env*`、构建依赖缓存、`CLAUDE.md`/`AGENTS.md`/`GEMINI.md`/`.cursor/rules/**`/`.claude/skills/**`/`.agents/**` 等持久配置及 `SPEC*`/`DESIGN*`/`TODO*`/`NOTES*` 通用文档。
- **确定性 `🟢` 与 AI 判读 `🟡` 严格分流**：
  - **Worktree `.env`/忽略文件哈希比对**：展开非缓存类忽略文件（含嵌套目录）并与主仓/当前保留 worktree 逐文件比对 SHA-256——字节完全一致的副本允许留在 `🟢` 直接清理（报告注明一致副本，不污染回收站），凡独占或内容有差异的文件归入 `🟡` 并在删前移入回收站/备份目录。
  - **严格 Stash 与空闲判定**：只读扫描全程启用 `git --no-optional-locks`（不触碰 `.git/index` 修改时间，不干扰并行会话锁），校验 reflog/提交/index/文件 mtime 全部静置 `>10 分钟`；Stash 仅在为空（含暂存区 `stash@{n}^2`）或工作区/暂存区（`^2`）/未跟踪树（`^3`）全部改动与 `<base_branch>`/`HEAD` 的 Git blob OID 完全一致时才进 `🟢`；未提交过的并行分支、含子模块的 worktree、`*.swp` 与窄匹配 AI 草稿（`PLAN*`、`docs/plans/`、`.claude/plans/` 等，并自动去重已注册的 Git worktree）全部留在 `🟡`。
- **防并发漂移执行与全量可恢复**：`clean --snapshot <tmp> --ids <csv>` 在执行前实时复验每项 SHA/OID/mtime/哈希、`<base_branch>` 实时祖先关系及父目录符号链接归属——扫描后被并行会话改动的项自动跳过（`drifted`）；严格按 `Worktree（先拷贝暂存独占忽略文件 + 脏态备份为受保护 stash，若 git worktree remove 被拒则自动回滚且不破坏原文件）→ 本地分支 → Stash（按 OID 动态定位降序删除，免疫索引偏移）→ 临时/草稿文件` 执行且永不使用 `--force`；所有待删文件统一走系统回收站（`trash`/`gio trash`/`trash-put`），无回收站环境自动退回 `~/.local/share/repo-clean-trash/<repo>/<ts>/`，临时快照以 `0600` 权限落盘并自动清理超 24 小时陈旧快照，输出可复制的 `git branch` / `git stash apply` 恢复回执（绝不运行 `git gc --prune=now`）。

## 安装

```bash
# 方式一：通过 npx skills 全局安装本技能
npx skills add lastxuanain/ainward-skills --skill repo-clean -g

# 方式二：克隆仓库后通过 link.sh 软链接本技能（详见根目录 README）
git clone https://github.com/lastxuanain/ainward-skills.git ~/ainward-skills
~/ainward-skills/scripts/link.sh --skills repo-clean
```
