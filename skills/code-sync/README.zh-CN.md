# code-sync（语义化代码同步与跨分支移植）

[English](README.md) | 简体中文

> 脚本驱动的语义化跨分支移植流（`v3.2.4`）：通过零第三方依赖的 Python 3 脚本（[`scripts/code_sync.py`](scripts/code_sync.py)）确定性完成离线探测（`--no-optional-locks`）、安全快进/隔离 worktree 准备（含供 `repo-clean` 识别的私有 gitdir 标记与 `--reuse-temp-worktree` 复用支持）、确认/审查前 `0600` 状态快照锁定与防漂移/防误删忽略文件提交，让 Agent 专注于**工程意图提炼**、**双向并行会话隔离**与**目标架构原生适配**（日常 `git merge / pull / push` 不误触发）。

## 快速触发

- **交互式启动（仅补全缺失项）**：`/code-sync` 或 `"代码同步"`、`"同步到分支"`、`"把改动同步到"`、`"code sync"`、`"semantic merge"`
- **带参直通（参数齐全且无冲突时零弹窗直奔结果）**：
  - `/code-sync 把本轮对话的改动同步到 main`
  - `/code-sync 将当前工作区改动同步到 release/v2`
  - `/code-sync 从 fix/order-timeout 同步到 main`

## 工作方式

```mermaid
flowchart LR
    A["1. code_sync.py sense（离线 --no-optional-locks）+ 范围锁定"] --> B["2. 目标最新快照三态语义核查"]
    B --> C{"3. 冲突分流"}
    C -- "目标已覆盖" --> Z["直接说明并结束（零弹窗）"]
    C -- "真冲突 / 分歧" --> D["单步拍板卡"]
    C -- "无冲突直通" --> E["4. code_sync.py prepare + 按目标架构适配 + 验证"]
    D --> E
    E --> F["5. code_sync.py snapshot + 精简交付（+ 可选 /agent-review 与 finish --snapshot）"]
```

- **确定性 Git 外壳 + AI 语义移植**：[`scripts/code_sync.py`](scripts/code_sync.py)（零第三方依赖，需 `git` + `python3`）分别承担 `sense`（全程 `--no-optional-locks`，不污染并行 worktree `.git/index` 修改时间，并检测目标工作区的 `skip-worktree`/`assume-unchanged` 索引标记、进行中 Git 操作/锁如 `MERGE_HEAD`/rebase/cherry-pick/revert/bisect/`index.lock`，以及占用 `<target>` 的失效 `prunable` worktree 注册）、`prepare`（安全 `merge --ff-only --no-overwrite-ignore`/`git fetch .` 快进、遇远端新增同名文件覆盖本地忽略文件时 fail-closed 报错、保护已挂载脏/特殊索引标记/进行中操作/失效注册目标 worktree、拦截残留同名临时目录并支持用户确认后 `--reuse-temp-worktree` 复用、在私有 gitdir 写入 `ainward-code-sync.json` 供 `repo-clean` 识别、绝不擅自 `git stash`）、`snapshot`（在用户确认或派发 `/agent-review` 前将目标分支、`base_sha`、marker 哈希、白名单文件与暂存区 SHA-256 指纹、特殊索引标记及唯一忽略文件状态封存至 OS 临时 `0600` 快照）与 `finish --snapshot`（永久拒绝对 `can_finish: false` 快照执行提交并报 `snapshot_not_finishable`；提交前实时复核分支、HEAD、marker、进行中操作/锁、文件与暂存区指纹并拦截 `skip-worktree`/`assume-unchanged` 及唯一/不可校验的非缓存忽略文件；提交后核验 Git hooks 执行后的真实提交文件清单、树内容与工作区/忽略文件/锁状态——发现任何越界或污染即保留临时目录不自动 `reset`，并在各类阻断/拒绝场景附带结构化 `agent_guidance`；全部通过后仅定向移除当前临时 worktree，不用 `--force` 也不执行全局 `worktree prune`，回执始终输出真实提交清单）。
- **双向并行硬隔离**：同步“本次对话的改动”时仅提取本会话真实修改/提交（零编辑时主动提醒确认，绝不静默扫 `target..source` 兜底）；目标端仅读相关文件的最新快照与直接调用方，不泛扫并行提交历史，不碰无关脏文件。
- **审查与确认**　快照使用临时索引和临时对象目录预演 Git 提交树，若 `--files` 显式混入未跟踪的 Git-ignored 路径直接 fail-closed 报错（`ignored_files_in_allowlist`），且仅将 Git 折叠为纯目录的缓存与噪声文件视为可跳过缓存——因此 `ops/build/`、`ops/target/` 等含已跟踪源码目录内的独占本地配置以及折叠项目构建目录（`build/`、`dist/`、`target/`）下的 `.env*` 均会受保护，同时自动跳过折叠的第三方依赖树（`node_modules/`、`.venv/`、`venv/`、`Pods/` 等），避免依赖包示例 `.env*` 触发误拦与全量遍历。`finish` 从暂存到提交期间锁定工作区索引，提交前比对暂存树与预演结果。缺少预演结果的旧快照或 `can_finish: false` 快照需经用户确认解除阻断后重新生成快照再提交。
- **收尾选项**　仅当 `can_finish: true` 时推荐提交并清理临时工作区。遇到阻断项时，确认卡会列出原因、遵循 `agent_guidance`、推荐保留工作区并隐藏提交选项。涉及复杂改写或跳测时，仍可选择 [`/agent-review`](../agent-review/README.zh-CN.md)。

遇到 `target_prunable_worktree` 时先保留登记。存储设备离线时请重新挂载。若目录已移动，确认新路径后可用 `git worktree repair <新路径>` 修复登记。若确定工作区已废弃，先用 [`/repo-clean`](../repo-clean/README.zh-CN.md) 只读检查暂存内容和进行中的 Git 操作。处理后重新运行 `sense`。

**嵌套工作区保护**　若临时目录下还有同仓库已登记的工作区，快照会列出 `nested_worktrees` 并标记 `can_finish: false`。`finish` 在提交前和清理前再次检查。若提交后才发现子工作区，会返回 `post_commit_nested_worktrees` 和真实提交 SHA，保留父子目录。

## 真实输出示例

<details>
<summary><strong>展开查看输出样例</strong> — 无冲突语义适配至隔离临时 worktree</summary>

```markdown
已同步 `feat/order-timeout` → `main`（隔离临时目录 `../orders-sync-main`，已基于本地缓存 `origin/main` 快进，未联网 fetch）：移植 1 项、目标已覆盖跳过 1 项｜验证：`pytest tests/test_timeout.py` 通过。

- 按工程意图将幂等重试保护适配到 `main` 重构后的 `OrderClient.submit()`（`order_client.py:64-89`、`test_timeout.py:12-45`），原生接入 `RetryPolicy` 配置而非机械回放旧 `max_retries` 参数。
- 跳过 `metrics.py` 超时计数改动：`main` 已在 `http_middleware.py:112` 统一埋点。
- 本次涉及目标架构适配改写，提交前可按需对 `../orders-sync-main` 运行 `/agent-review` 做独立核查。

[收尾确认卡]
1. (Recommended) 提交本次同步改动到 `main` 并清理临时 worktree
2. 提交前先对 `../orders-sync-main` 运行 `/agent-review` 独立审查
3. 保留未提交改动与临时 worktree，由我手动检查
```

</details>

## 安装

```bash
# 方式一（推荐）：克隆仓库后通过 scripts/link.sh 软链接本技能
# 国内推荐（Gitee 镜像，免代理直连；或改用 https://github.com/lastxuanain/ainward-skills.git）
git clone https://gitee.com/lteworkplace/ainward-skills.git ~/ainward-skills
~/ainward-skills/scripts/link.sh --skills code-sync

# 方式三（零克隆仅装技能）：通过 npx skills 全局安装本技能
npx skills add https://gitee.com/lteworkplace/ainward-skills --skill code-sync -g
# 或 GitHub 源：npx skills add lastxuanain/ainward-skills --skill code-sync -g
```

**方式二（原生插件安装，覆盖 Claude Code / Antigravity / Codex）**详见[主仓库文档](../../README.zh-CN.md#快速安装)。
