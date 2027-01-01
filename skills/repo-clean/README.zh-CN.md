# repo-clean（低心智负担仓库与关联工作区清理）

[English](README.md) | 简体中文

> 面向 PR 合入与并发多 Agent 任务后的确定性脚本化清理流（`v3.2.6`）。通过零第三方依赖的 Python 3 脚本（[`scripts/repo_clean.py`](scripts/repo_clean.py)）一次性完成离线只读扫描、`.env` SHA-256 哈希比对、`code-sync` 临时工作区安全识别、静置时间判定与 TOCTOU 防漂移执行——**将 100% 确定性安全项归入 `🟢` 一键清理，为 `🟡` 模糊项预打包受限预览供 AI 给出 1 句摘要与 `(推荐：删/留)`**，通过删前持久落盘备份、系统回收站/仓库外备份目录与 Commit SHA 回执保障唯一数据可恢复。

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

- **硬保护底线（`scan` 与 `clean` 双重强制）**：仅覆盖当前仓库与 `git worktree list` 关联检出；无条件保护当前活跃、主工作区、`locked` 以及存在进行中 Git 操作/锁的 worktree（merge/rebase/cherry-pick/revert/bisect/`index.lock`，以及正在 rebase 或 bisect 中的分支，并在扫描汇总中注明被保护跳过的 worktree）、`main`/`master`/`develop`/`dev`/`release/*`、远端 `origin` 分支、所有 Git 已跟踪文件、保留工作区内的 `.env*`、构建依赖缓存、`CLAUDE.md`/`AGENTS.md`/`GEMINI.md`/`.cursor/{rules,skills,agents,commands}/**`/`.claude/{skills,agents,commands,rules}/**`/`.codex/{skills,agents}/**`/`.opencode/{skills,agents}/**`/`.agents/**`（含 `.agent/**`、`_agents/**`、`_agent/**`）等持久配置及 `SPEC*`/`DESIGN*`/`TODO*`/`NOTES*` 通用文档。
- **确定性 `🟢` 与 AI 判读 `🟡` 严格分流**：
  - **Worktree `.env`/忽略文件哈希比对**：仅跳过 Git 折叠为纯目录的缓存与噪声文件，对 `ops/build/`、`ops/target/` 等含已跟踪源码目录内的独占忽略文件以及折叠项目构建目录（`build/`、`dist/`、`target/`）下的 `.env*` 一律展开并与主仓/当前保留 worktree 逐文件比对 SHA-256，同时自动跳过折叠的第三方依赖树（`node_modules/`、`.venv/`、`venv/`、`Pods/` 等），避免依赖包示例 `.env*` 误降级或触发全量遍历——字节完全一致的副本允许留在 `🟢` 直接清理（报告注明一致副本，不污染回收站），凡独占或内容有差异的文件归入 `🟡` 并在删前移入回收站/备份目录。
  - **严格分支祖先、Stash、`code-sync` 临时工作区与空闲判定**：只读扫描全程启用 `git --no-optional-locks`（不触碰 `.git/index` 修改时间，不干扰并行会话锁），校验 reflog/提交/index/文件 mtime 全部静置 `>10 分钟`；分支仅在真正合入 `<base_branch>`（Git 祖先关系）时才进 `🟢`，仅凭 `git cherry` 补丁等价的未合并分支及挂载它的 worktree 一律归入 `🟡` 并附带 `commits_ahead`/`diff_stat` 预览供 AI 语义核对（避免空白不敏感 patch-id 误删缩进/逻辑偏离分支）；Stash 仅在为空（含暂存区 `stash@{n}^2`）或工作区/暂存区（`^2`）/未跟踪树（`^3`）全部改动与 `<base_branch>`/`HEAD` 的 Git blob OID 完全一致时才进 `🟢`；对携带私有 gitdir 校验标记且干净静置的 `code-sync` 临时 worktree 识别为 `🟢`（`stale_code_sync_worktree`，仅删临时检出目录、绝不删除受保护分支）；未带标记的历史 `*-sync-*` 目录、未提交过的并行分支、含子模块或非 sparse `skip-worktree`/`assume-unchanged` 索引标记的 worktree、`*.swp` 与窄匹配 AI 草稿（`PLAN*`、`docs/plans/`、`.claude/plans/` 等，并自动去重已注册的 Git worktree）全部留在 `🟡`。
- **防并发漂移执行与全量可恢复**：`clean --snapshot <tmp> --ids <csv>` 在执行前实时复验每项 SHA/OID/mtime/哈希、`<base_branch>` 实时祖先关系与 `🟢` worktree/stash 判绿依据（`base_sha` / `HEAD`）、特殊索引标记及父目录符号链接归属——扫描后被并行会话改动的项自动跳过（`drifted`），含子模块或 `skip-worktree`/`assume-unchanged` 标记的 worktree 直接 refuse；严格按 `Worktree（删除前先将独占忽略文件持久写入 fallback_dir——备份路径不可用时直接中止且原数据零改动；脏态备份为受保护 stash；仅通过定向 git worktree remove 移除选中项，绝不使用 --force 也绝不执行全局 git worktree prune 连带误清其他失效 worktree；若被拒则清理刚写入的副本并以 --index 回滚 stash 且不污染回收站；删除成功后在 auto 模式下再尽力移入系统回收站，移入失败则安全保留在 fallback_dir）→ 本地分支 → Stash（删除前复核 🟢 实时匹配依据并按 OID 重新定位，删除后核对 Git 回执）→ 临时/草稿文件` 执行；待删草稿/临时文件统一走系统回收站（`trash`/`gio trash`/`trash-put`），无回收站环境自动退回 `~/.local/share/repo-clean-trash/<repo>/<ts>/`，临时快照以 `0600` 权限落盘并自动清理超 24 小时陈旧快照，输出可复制的 `git branch` / `git stash apply --index` 恢复回执（在分叉分支遇索引冲突时提示改用 `git stash branch <name> <oid>` 而非去掉 `--index`；绝不运行 `git gc --prune=now`）。

如果其他工作区恰好在删除时写入 stash，Git 回报的删除对象可能与选择不符。脚本会尝试把误删的对象放回 stash 列表顶部，报告实际 OID、恢复结果与结构化 `agent_guidance`，并停止后续 stash 删除。

工作区目录失联时，Git 的独立索引里仍可能留有暂存内容。请先重新挂载存储设备。若目录已移动，确认新路径后可用 `git worktree repair <新路径>` 修复登记。仅在登记信息可核实、索引干净且已静置时才允许清理。游离提交还须有保留的分支、标签或远程跟踪引用可达。检查失败或旧快照缺少登记指纹时，脚本会跳过该项，处理后需重新扫描。

**嵌套工作区保护**　`scan` 会从候选中排除包含同仓库其他已登记工作区的父目录，在 `summary.protected_parent_worktrees` 中列出父子路径。`clean` 在执行前和备份后重新读取登记清单。即使子工作区位于被忽略的 `node_modules/` 中，也会保留父目录。

## 真实输出示例

<details>
<summary><strong>展开查看输出样例</strong> — 双区扫描清单、单步确认卡与恢复回执</summary>

```markdown
扫描完成：共 4 项可归整（约释放 148 MB）｜ 🟢 确定安全 2 项 ｜ 🟡 需拍板 2 项

🟢 确定安全（2 项）
- #1 [worktree] `app-sync-main`（146 MB）— code-sync 临时工作区，仅删目录不删 `main` 分支（含与主仓一致的 `.env`）
- #2 [branch] `fix/stale-retry` — 已合入 `main`，静置 3 天

🟡 需拍板（2 项）
- #3 [branch] `feat/export-v2` — 领先 2 提交（`exportCsv.ts`），核心逻辑已随 squash 提交 `9a41c2f` 合入 `main` → (推荐：删 — 已等价合入)
- #4 [scratch] `PLAN-oauth-migration.md`（18 KB）— 含尚未落地的 PKCE 切换步骤（`auth.ts` 中未实现）→ (推荐：留 — 进行中草稿)

[单步决策卡]
1. (Recommended) 清理全部 🟢 + 推荐删除的 🟡（#1, #2, #3，共 3 项）
2. 仅清理全部 🟢（共 2 项），保留全部 🟡
3. 先执行 git fetch --prune 刷新远端状态后再重扫
4. 暂不清理

---
已清理 3 项（释放 146 MB）｜跳过 0 项｜保留 🟡：#4（`PLAN-oauth-migration.md`）
恢复命令：
  git branch fix/stale-retry 4e8b21a
  git branch feat/export-v2 81d904c
```

</details>

## 安装

```bash
# 方式一（推荐）：克隆仓库后通过 scripts/link.sh 软链接本技能
# 国内推荐（Gitee 镜像，免代理直连；或改用 https://github.com/lastxuanain/ainward-skills.git）
git clone https://gitee.com/lteworkplace/ainward-skills.git ~/ainward-skills
~/ainward-skills/scripts/link.sh --skills repo-clean

# 方式三（零克隆仅装技能）：通过 npx skills 全局安装本技能
npx skills add https://gitee.com/lteworkplace/ainward-skills --skill repo-clean -g
# 或 GitHub 源：npx skills add lastxuanain/ainward-skills --skill repo-clean -g
```

**方式二（原生插件安装，覆盖 Claude Code / Antigravity / Codex）**详见[主仓库文档](../../README.zh-CN.md#快速安装)。
