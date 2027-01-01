# Ainward Skills

[English](README.md) | 简体中文 | [GitHub 官方主仓](https://github.com/lastxuanain/ainward-skills) | [Gitee 国内镜像](https://gitee.com/lteworkplace/ainward-skills)

**Ainward Skills** 是一套**极低认知负担、基于真实代码证据、边界锋利**的开源工程化 [Agent Skills](https://agentskills.io) 套件（MIT 协议），兼容 **Antigravity、Claude Code、Codex、OpenCode 与 Cursor** 五大 AI 编程宿主。本套件包含 **7 个研发闭环与前端工艺技能**、**5 宿主原生只读代码审查子 Agent**、**零第三方依赖 Python 3 确定性 Git 脚本**与 **23 组公开黄金行为评测（[`evals/`](evals/README.md)）**；Gitee 镜像与 GitHub 主仓通过 GitHub Actions 自动实时同步，提交记录与版本标签完全一致，方便国内开发者免代理高速安装。

```mermaid
flowchart LR
    E["0. project-evolution — 主动演进与深度探索"] -.-> P["1. plan-review — 编码前对焦与完整计划"]
    P --> C(["编写代码 (可选 frontend-craft)"])
    C --> W["2a. work-report — 一屏改动交底"]
    C --> A["2b. agent-review — 独立子 Agent 审查"]
    A -. 验收交接 .-> W
    W & A --> S["3. code-sync — 跨分支语义移植"]
    S --> R["4. repo-clean — 仓库与残余清理"]
    R -.-> E
```

---

## 核心研发闭环工作流（6 个按需显式触发）

| Skill | 一句话定位 | 触发方式 | 文档 |
|-------|------------|----------|------|
| **[project-evolution](skills/project-evolution/README.zh-CN.md)** | 轻量、通用、最小必要约束的项目主动演进伙伴（不限领域）：不预设分析维度、固定流程或输出模板，基于实际证据与项目整体价值主动发现盲区、潜在需求、跨维度关联与机会，或深度质疑与拓展用户想法，仅在重要决策或实质性变更前停下确认授权。 | `/project-evolution`、`"项目演进"`、`"审视项目"`、`"拓展想法"`、`"what am I missing"`、`"explore this idea"` | [详情 →](skills/project-evolution/README.zh-CN.md) |
| **[plan-review](skills/plan-review/README.zh-CN.md)** | 动笔前先读源码，用 2–3 句大白话还原真实痛点与目标（破除 XY 问题、带代码定位纠偏），仅对真分歧提问，交付自包含完整执行计划（全量文件与契约清单、有序步骤 `1..N`、可执行验收方案）。 | `/plan-review`、`"方案评审"`、`"需求纠偏"`、`"对齐需求"`、`"复述需求"`、`"in-your-own-words"` | [详情 →](skills/plan-review/README.zh-CN.md) |
| **[work-report](skills/work-report/README.zh-CN.md)** | 改完代码后一屏按功能模块讲清改了什么（附可点击文件行号链接），主动用 `⚠️` 坦白临时变通与隐式假设，如实汇报验证结果，有验收约定时保留原编号、待验项和用户明确同意的延期。 | `/work-report`、`"向我汇报"`、`"工作汇报"`、`"汇报一下这次改动"` | [详情 →](skills/work-report/README.zh-CN.md) |
| **[agent-review](skills/agent-review/README.zh-CN.md)** | 派发零偏见独立只读子 Agent 沿上下游调用方与横向复用链排查“修 A 坏 B”与静默吞错（支持零污染逐字引用用户已确认的 `Goal / 分叉结论 / Non-Goals / 验收命令` 契约，不夹带作者自辩），`Pass` 3 行收工，检出 `P0/P1` 提供一键修复闭环；附带 Antigravity、Claude Code、Codex（OS 级只读沙箱）、OpenCode 与 Cursor（`readonly: true`）五宿主原生只读子 Agent 适配器。 | `/agent-review`、`"审查一下"`、`"独立审查"`、`"独立代码审查"` | [详情 →](skills/agent-review/README.zh-CN.md) |
| **[code-sync](skills/code-sync/README.zh-CN.md)** | 脚本驱动的跨分支语义移植：由零依赖 Python 3 脚本确定性完成 `--no-optional-locks` 探测、安全快进/隔离 `worktree` 准备（含供 `repo-clean` 识别的私有 gitdir 标记）与快照封存防漂移/防误删忽略文件提交，AI 专注工程意图提炼与目标架构原生适配。 | `/code-sync`、`"代码同步"`、`"同步到分支"`、`"把改动同步到"` | [详情 →](skills/code-sync/README.zh-CN.md) |
| **[repo-clean](skills/repo-clean/README.zh-CN.md)** | 脚本驱动的仓库与关联 `worktree` 清理流：用零依赖 Python 3 脚本确定性完成扫描、`.env` SHA-256 比对、`code-sync` 临时工作区安全识别、静置校验与 TOCTOU 防漂移执行，`🟢` 一键安全清理、`🟡` 预打包摘要给 AI 判读，附回收站/仓库外备份与 SHA 恢复回执。 | `/repo-clean`、`"清理仓库"`、`"清理工作区"`、`"清理 worktree"`、`"清理中间产物"` | [详情 →](skills/repo-clean/README.zh-CN.md) |

## 可选领域工程规范（按前端任务自动生效）

| Skill | 一句话定位 | 触发方式 | 文档 |
|-------|------------|----------|------|
| **[frontend-craft](skills/frontend-craft/README.zh-CN.md)** | Design-Engineer 级 UI 视觉与交互生成工艺（核心 `SKILL.md` + 按需懒加载 [`references/design-craft-playbook.md`](skills/frontend-craft/references/design-craft-playbook.md)）：剥离纯工程架构与底层 Web API 说教，默认走强年轻化视觉主次与焦点强化、现代表面/控件工艺与去旧 ERP 组件库默认味（干掉 AntD 双字空格按钮/原生拖拽柄/白底套白框）、按风险分级的二次弹窗、利落动作动词微文案、弹簧触发器微交互与实页验收，同时守住五态异步、CJK IME 与 1 行微调克制。 | 新建/重构/打磨前端 UI 自动生效，或 `/frontend-craft`、`"前端规范"`、`"UI 规范"`、`"视觉交互"`、`"去 AI 味"` | [详情 →](skills/frontend-craft/README.zh-CN.md) |

---

## 真实效果速览

<details>
<summary><strong>展开查看 3 个代表性真实输出切片</strong> — <code>plan-review</code>（纠偏+计划）、<code>work-report</code>（一屏交底）、<code>repo-clean</code>（双区卡片+恢复回执）</summary>

#### 1. `plan-review` — 动手前先穿透 XY 问题并锁定完整契约
```markdown
**本意、纠偏与边界**
单次导出超 1 万条账单会撞到网关 30s 超时；目标是将 CSV 导出改为异步提交 + 状态轮询下载，且不重写查询引擎。
- 现实纠偏：没必要新引 Redis/BullMQ —— `jobs.ts:18-45` 已有基于 Postgres 的 `enqueueJob()` 队列（财务报表正在复用）→ 直接复用，避免新增基础设施运维成本。
- Non-Goals：不改 PDF 导出与账单 SQL 筛选逻辑。

**全量改动文件与契约清单**
- [修改] `exportRoutes.ts:24-61` — `POST /exports` 改为返回 `202 { jobId }`，新增租户隔离的 `GET /exports/:jobId`。
- [新增] `invoiceExportJob.ts` — 异步导出 Worker，写对象存储并更新 `export_jobs.status`。
- [修改] `exportRoutes.test.ts:12-88` — 覆盖 `202` 入队、轮询完成与失败态断言。

**有序执行步骤与兜底**
1. 新增 `invoiceExportJob.ts`，以 `(tenantId, requestHash)` 做幂等去重，异常显式落库为 `failed`（严禁静默吞错）。
2. 修改 `exportRoutes.ts` 接入 `enqueueJob("invoice_export", ...)` 并补充跨租户 `404` 校验。
3. 补齐 `exportRoutes.test.ts` 正反用例。

**可执行验收方案**
- `pnpm test exportRoutes.test.ts` — 5 条用例全绿。
- `pnpm tsc --noEmit` — 零类型错误。

确认即可按此计划实施，或直接指出微调点。
```

#### 2. `work-report` — 一屏讲清改动、坦白 `⚠️` 妥协与实测状态
```markdown
已完成 — 共 2 块 / 4 个文件｜验证：`pnpm test auth` 通过，E2E 未验证｜⚠️ 1 项隐式假设

#1 Token 并发刷新单飞锁 — `tokenClient.ts:34-79`、`authStore.ts:18-41`
- 将并发 401 触发的多次 refresh 请求合并为同一个在途 Promise，避免并发请求互相作废新下发的 refresh token。
- ⚠️ 取舍与假设：在途锁仅限当前浏览器标签页内生效（未通过 `BroadcastChannel` 跨标签页同步），多标签页同时过期仍可能并发刷新。
- 验证情况：Ran `pnpm test auth` — 11 passed。

#2 [配套] 补充 `RefreshState` 类型定义与单测 Mock（`authTypes.ts:9`、`authMocks.ts:44`）— 未验证：Playwright E2E 依赖本地测试库未启动。
```

#### 3. `repo-clean` — 确定性 `🟢` 与 AI 判读 `🟡` + 单步确认卡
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

# 清理完成后自动输出可复制恢复回执：
# git branch fix/stale-retry 4e8b21a
# git branch feat/export-v2 81d904c
```

</details>

---

## 快速安装

> **国内直连提示**：以下安装方式均优先提供 **Gitee 国内高速镜像**（免代理直连），也可随时替换为 GitHub 官方源。

**五宿主兼容与只读隔离能力矩阵（选对安装路径以获得完整宿主层只读 `agent-review` 子 Agent）：**

| AI 编程宿主 | 推荐安装路径 | 原生只读 `agent-review` 子 Agent | 宿主层只读隔离机制 | 国内免代理安装 |
|------------|--------------|----------------------------------|--------------------|----------------|
| **Claude Code** | 方式一（`scripts/link.sh`）**或** 方式二（原生插件） | 支持（[`hosts/claude/agents/agent-review.md`](hosts/claude/agents/agent-review.md)） | 禁用 `Write` / `Edit` / `NotebookEdit` | 支持 Gitee 克隆与插件市场 URL |
| **Antigravity** | 方式二（原生插件 — 克隆或 `plugins.json`） | 支持（根 [`agents/agent-review.md`](agents/agent-review.md)） | 仅授 `read_file` / `run_command` / `manage_task` | 支持 Gitee 克隆 |
| **Codex** | 方式一（`scripts/link.sh`，全量含子 Agent）；方式二仅装技能 | 支持（[`hosts/codex/agents/agent-review.toml`](hosts/codex/agents/agent-review.toml)） | OS 级 `sandbox_mode = "read-only"` | 支持 Gitee 克隆 |
| **OpenCode** | 方式一（`scripts/link.sh`） | 支持（[`hosts/opencode/agents/agent-review.md`](hosts/opencode/agents/agent-review.md)） | `mode: subagent` + `edit: deny, task: deny` | 支持 Gitee 克隆 |
| **Cursor** | 方式一（`scripts/link.sh`） | 支持（[`hosts/cursor/agents/agent-review.md`](hosts/cursor/agents/agent-review.md)） | `readonly: true` 只读子 Agent | 支持 Gitee 克隆 |

### 方式一：Git 克隆 + `scripts/link.sh`（Claude Code / Codex / OpenCode / Cursor 推荐 — `git pull` 即刻生效）

```bash
# 国内推荐（Gitee 高速镜像，免代理直连）
git clone https://gitee.com/lteworkplace/ainward-skills.git ~/ainward-skills
# 或使用 GitHub 官方主仓：
# git clone https://github.com/lastxuanain/ainward-skills.git ~/ainward-skills

# 自动识别本机已安装的 Agent（Antigravity / Claude Code / Codex / OpenCode / Cursor）
# 同步建立全部技能及对应宿主的原生只读 agent-review 子 Agent 软链接（Claude / Codex / OpenCode / Cursor）
~/ainward-skills/scripts/link.sh

# 纯后端 / 基础设施开发者可排除前端自动规范、跳过子 Agent 同步，或按需指定子集 / 查看状态
~/ainward-skills/scripts/link.sh --exclude frontend-craft --prune
~/ainward-skills/scripts/link.sh --no-agents --prune
~/ainward-skills/scripts/link.sh --skills plan-review,agent-review,code-sync
~/ainward-skills/scripts/link.sh --status
```

选中 `agent-review` 时，`link.sh` 会自动将对应宿主的只读审查子 Agent 软链到 `~/.claude/agents/agent-review.md`（禁用 `Write`/`Edit`/`NotebookEdit`）、`~/.codex/agents/agent-review.toml`（OS 级 `sandbox_mode = "read-only"`）、`~/.config/opencode/agents/agent-review.md`（`mode: subagent`、`permission: { edit: deny, task: deny }`）及 `~/.cursor/agents/agent-review.md`（`readonly: true`），绝不覆盖已有本地文件或异源软链，并在自动探测模式下自动跳过已安装完整原生插件的宿主（Claude Code / Antigravity）以防重复注册。*（未装原生插件时，Antigravity 通过 `link.sh` 仅软链技能目录并给出提示；如需注册只读 `agents/agent-review.md`，请使用方式二原生插件安装。）*

### 方式二：原生 Plugin 安装（Claude Code、Antigravity 与 Codex）

通过宿主原生插件体系一键安装版本化 7 合 1 技能套件：
- **Claude Code**：安装全部 7 个技能并通过 `.claude-plugin/plugin.json` 的 `agents` 字段指向 [`hosts/claude/agents/agent-review.md`](hosts/claude/agents/agent-review.md)（禁用 `Write`/`Edit`/`NotebookEdit`）；插件模式下技能与子 Agent 带命名空间 `/ainward-skills:<skill>` 与 `ainward-skills:agent-review`。
- **Antigravity**：安装全部 7 个技能并加载仓库根 [`agents/agent-review.md`](agents/agent-review.md)（`subagent: true`、`mainAgent: false`、`tools: [read_file, run_command, manage_task]`，不含 `write_file`/`edit_file`）。
- **Codex**：通过 [`.agents/plugins/marketplace.json`](.agents/plugins/marketplace.json) 与 [`.codex-plugin/plugin.json`](.codex-plugin/plugin.json) 原生安装全部 7 个技能。*（Codex 插件目前仅打包 `skills/`，不自动注册自定义 `.toml` 子 Agent；国内免代理安装或需要 `~/.codex/agents/agent-review.toml` 的 OS 级 `sandbox_mode = "read-only"`，请优先使用方式一 `scripts/link.sh`。）*

*（Claude Code 与 Antigravity 插件在宿主层禁用文件编辑工具，同时保留只读命令排查能力，并辅以 [`references/reviewer-charter.md`](skills/agent-review/references/reviewer-charter.md) 与前后 `git status` 校验。）*

```bash
# Claude Code：添加 Marketplace 并安装插件
#   国内镜像（显式 https:// 与 .git）：
/plugin marketplace add https://gitee.com/lteworkplace/ainward-skills.git
#   或 GitHub 官方源：
# /plugin marketplace add lastxuanain/ainward-skills
/plugin install ainward-skills@ainward-skills

# Antigravity：注册包含根 plugin.json 的实体仓库目录（plugins/ 下的软链接不会被发现）
#   (a) 直接从 Gitee 国内镜像克隆到插件目录（或替换为 GitHub 地址）：
git clone https://gitee.com/lteworkplace/ainward-skills.git ~/.gemini/config/plugins/ainward-skills
#   (b) 或通过 ~/.gemini/config/plugins.json 复用已有本地克隆（如 ~/projects/ainward-skills），免二次克隆：
#       { "entries": [{ "path": "~/projects", "include_only": ["ainward-skills"] }] }

# Codex：添加 Marketplace 并安装插件（技能包，需 GitHub 网络；国内推荐直接用方式一）
codex plugin marketplace add lastxuanain/ainward-skills
codex plugin add ainward-skills@ainward-skills
```

> **避免双份加载**：若从方式一（`link.sh`）切换到方式二（原生插件），请先执行 `./scripts/link.sh --targets <claude|antigravity|codex> --unlink`，防止同名技能与子 Agent 重复发现。

### 方式三：使用 `npx skills` 仅装技能（零克隆快速体验）

```bash
# 国内推荐（从 Gitee 镜像全局安装全套技能，省略 -g 则仅安装到当前项目目录）
npx skills add https://gitee.com/lteworkplace/ainward-skills -g

# 或按需全局选装（如纯后端环境跳过自动触发的 frontend-craft）
npx skills add https://gitee.com/lteworkplace/ainward-skills --skill plan-review --skill agent-review --skill code-sync --skill repo-clean -g

# 也可从 GitHub 官方主仓安装：
# npx skills add lastxuanain/ainward-skills -g

npx skills update   # 后续同步更新
```

> **关于 `agent-review` 子 Agent 的说明**：`npx skills` 仅安装 `skills/*`（含 `skills/agent-review/references/reviewer-charter.md`），**不会**安装各宿主的原生只读子 Agent 适配器；该模式下 `agent-review` 会自动按需懒加载宪章走回退路径。如需宿主层强制只读子 Agent，请使用方式一（`scripts/link.sh`，覆盖 Claude Code / Codex / OpenCode / Cursor）或方式二（原生插件，覆盖 Claude Code / Antigravity）。

---

## 设计原则

- **Proposal / Result-First（极低认知负担）**：拒绝连环多选题审讯与八股公文墙——次级取舍由 AI 先给推荐解，无冲突直奔结果，仅在真正需要人类判断的硬分歧或风险点停下拍板。
- **Codebase-Grounded（拿真实代码证据说话）**：所有方案纠偏、改动交底与缺陷报告均绑定可点击代码文件与行号定位；未实际运行的测试一律坦诚标记 `Not verified`，绝不捏造通过。
- **Isolated Verification（零偏见审查与并行安全）**：通过独立只读子 Agent 剥离实现者确认偏见，通过会话级范围硬锁定与隔离 `git worktree` 杜绝并行开发串线。

---

## 常见问题与典型场景（FAQ）

### AI 写代码经常“修 A 坏 B”或改完直接自夸通过，如何实现独立代码审查？
使用 [`agent-review`](skills/agent-review/README.zh-CN.md)（触发词 `/agent-review` 或 `"独立审查"`）。它会剥离写代码会话中的作者解释，派发独立只读子 Agent 沿**上游调用方、下游副作用与横向共享工具链**执行三维调用图排查；同时通过 5 宿主原生只读适配器（如 Codex OS 级 `sandbox_mode = "read-only"`、Cursor `readonly: true`、Claude Code 禁用 `Write/Edit`）保证审查绝不改仓，无问题 3 行收工，检出 `P0/P1` 阻断项提供一键修复闭环。

### 怎么防止 AI 还没理解真实需求就直接动手乱改代码（XY 问题）？
编码前调用 [`plan-review`](skills/plan-review/README.zh-CN.md)（触发词 `/plan-review` 或 `"方案评审"`）。它会先只读检索真实源码与测试脚本，用 2–3 句大白话还原真实痛点与目标、带代码行号戳穿重复造轮子或架构冲突，仅对真分歧提问，并在**未获显式确认前严格保持只读**，交付单条自包含的四要素完整计划（全量文件清单、有序步骤、可执行验收命令）。

### AI 生成的前端页面“AI 味”很重、跨页样式割裂怎么解决？
启用 [`frontend-craft`](skills/frontend-craft/README.zh-CN.md)（新建/打磨 UI 自动触发，或 `/frontend-craft`、`"视觉交互"`、`"去 AI 味"`）。它先承接仓库既有 Token 与组件（不擅自加包），以单视口焦点锚点与三层权重拉开视觉主次，按风险分级设计二次弹窗（可撤销走 `Undo Toast`、轻确认用锚定 `Popover`/就地变形、高危才出后果明示居中窗）与动作动词微文案，在焦点触发器上应用尊重 `prefers-reduced-motion` 的年轻化弹簧微交互，并守住 `Loading / Empty / Error / Overflow / Pending` 异步五态、中文输入法防误提交（`isComposing || keyCode === 229`）与有浏览器时的桌面/移动端实页走查验收。

### 多分支或并发多 AI 会话开发时，如何安全跨分支同步代码与清理残留 worktree？
用 [`code-sync`](skills/code-sync/README.zh-CN.md) 与 [`repo-clean`](skills/repo-clean/README.zh-CN.md) 组合闭环。两者均以**零依赖 Python 3 脚本**执行确定性 Git 操作（全程 `--no-optional-locks` 不干扰并行会话锁）：`code-sync` 在隔离临时 `worktree` 按目标架构语义移植并经 `0600` 状态快照与 `finish --snapshot` 防漂移核验提交；`repo-clean` 通过 `.env` SHA-256 比对、私有 marker 识别与删前持久备份实现 `🟢` 一键安全清理并输出 Commit SHA 恢复回执。

### Ainward Skills 和普通的 Prompt 提示词模板集合有什么区别？
普通 Prompt 集合只有文本指令、缺乏确定性防线且容易膨胀常驻上下文。Ainward Skills 把高风险 Git/清理操作下沉到零依赖 Python 脚本与 TOCTOU 防漂移核验，把代码审查隔离到 5 宿主原生只读子 Agent，通过 CI 门禁将全部 7 个技能的常驻描述严格控制在 2,000 字符以内，并内置 23 组可复现的公开正反对照行为评测集（[`evals/`](evals/README.md)）。

### 国内网络访问 GitHub 不稳定，如何免代理安装并保持与主仓同步？
直接使用官方国内镜像 [`https://gitee.com/lteworkplace/ainward-skills`](https://gitee.com/lteworkplace/ainward-skills)（支持 `git clone`、`scripts/link.sh`、Claude Code `/plugin marketplace add https://gitee.com/lteworkplace/ainward-skills.git` 及 `npx skills add https://gitee.com/lteworkplace/ainward-skills -g`）。GitHub 主仓每次推送 `main` 分支或发布 `v*` 版本标签时，GitHub Actions 都会自动把完整历史与标签镜像同步到 Gitee，执行 `git pull` 即可零延迟跟进最新版。

---

## 验证与评测体系

套件质量由三层互补防线共同保障：

- **仓库内确定性门禁（`tests/` + CI）**：在 GitHub Actions 中跨 Ubuntu（`ubuntu-24.04` Python `3.9`；`ubuntu-latest` Python `3.12` / `3.13`）与 `macos-latest`（`3.12`）运行零依赖校验（`bash -n scripts/link.sh`、`python3 scripts/sync_agents.py --check`、`python3 -m unittest discover -s tests -v`），覆盖 `code_sync.py` / `repo_clean.py` 的 Git、私有 marker、TOCTOU 与跨技能安全契约（审查后漂移拦截、同名源码目录内唯一忽略文件保护、`git stash apply --index` 真实回放验证与删前持久备份事务）、`scripts/link.sh` 技能与子 Agent 软链同步、Agent Skills 规范与常驻描述预算、中英文档一致性、插件图标规范、多宿主插件清单一致性（Claude Code / Antigravity / Codex）、公开 `evals/` 结构校验及五宿主 `agent-review` 宪章一致性；发版前辅以宿主官方严格校验（`claude plugin validate . --strict --profile directory`、`agy plugin validate . --strict`）。
- **仓库内公开黄金行为评测（`evals/` + `tests/behavioral_smoke.md`）**：[`evals/`](evals/README.md) 收录 23 组自包含 Git 夹具的红线与正反对照用例（覆盖全部 7 个技能），任何贡献者均可直接执行 `claude plugin eval . --scaffold --allow-tools Bash Write Edit --no-publish`（自带 `--ablation with-without` 有无插件基线对照；只读红线用例在隔离沙箱内刻意授予 `Write`/`Edit` 以确保只读止步可证伪，`both` 臂评分保持插件无关）验证 `plan-review` XY 纠偏、只读止步、跨环节规划与实施后逐项验收、`agent-review` 防绕过 `Skill → Agent` 路由、横向 P0 回归检出、配对样本的漏报、误报与逐项证据、派发上下文防泄漏、逐字 `Non-Goals` 契约审查与配对 R2 `Fix-Verification` 收敛（用户豁免透传、`Pre-existing` 非阻断与 `P0` 逃生阀）、`work-report` 诚实 `Not verified` 与同会话规划、实施、独立审查和验收交接、`code-sync` 零编辑保护、脚本驱动的分叉目标分支决策门与配对无冲突自主移植、`repo-clean` 脚本只读扫描与多宿主配置保护、`project-evolution` 实证前提质疑与零提示开放式结构审视，以及 `frontend-craft` 后台建页护栏、年轻化视觉层级/风险分级弹窗/弹簧微交互、老旧 AntD/ERP 弹窗现代化改造与 1 行微调克制，并辅以 [tests/behavioral_smoke.md](tests/behavioral_smoke.md) 按需人工冒烟清单。
- **外部多宿主对照评测（`ainward-skillops`，仓库外维护的内部评测平台）**：在隔离环境下面向真实宿主（OpenCode、DeepSeek Harness、Claude Code、Codex）持续运行 baseline vs. with-skill 对照实验，追踪 ITT / per-protocol 质量增益（Uplift）、自然触发率、Token 与耗时成本、散装技能与宿主原生只读子 Agent 效果对比，以及多分支 / worktree 场景下的 `repo-clean` / `code-sync` 遵循度。

---

## 仓库结构与许可证

```text
ainward-skills/
├── .agents/plugins/        # Codex 插件 Marketplace 清单（marketplace.json）
├── .claude-plugin/         # Claude Code 插件与 Marketplace 清单（plugin.json、marketplace.json）
├── .codex-plugin/          # Codex 原生插件清单（plugin.json）
├── plugin.json             # Antigravity 原生插件清单
├── assets/
│   └── icon.png            # 共享 512x512 插件图标（兼容 Claude Code、Antigravity 与 Codex）
├── agents/
│   └── agent-review.md     # Antigravity 原生只读代码审查子 Agent（由 references/reviewer-charter.md 同步生成）
├── hosts/
│   ├── claude/agents/      # Claude Code 只读代码审查子 Agent（插件重定向与 ~/.claude/agents/）
│   ├── codex/agents/       # Codex 只读审查子 Agent TOML（OS 只读沙箱，~/.codex/agents/）
│   ├── opencode/agents/    # OpenCode 只读审查子 Agent（~/.config/opencode/agents/）
│   └── cursor/agents/      # Cursor 只读审查子 Agent（readonly: true，~/.cursor/agents/）
├── evals/                  # 公开黄金行为评测集（兼容 `claude plugin eval`，自包含隔离 Git 夹具）
├── scripts/
│   ├── link.sh             # 多 Agent 技能与宿主子 Agent 软链同步、子集筛选与失效链接清理脚本
│   └── sync_agents.py      # 从 references/reviewer-charter.md 单源同步并校验五宿主适配器的零依赖脚本
├── skills/
│   └── <skill-name>/
│       ├── SKILL.md        # Agent 读取的精炼核心指令
│       ├── references/     # 可选按需懒加载参考规范（如 agent-review 审查宪章单源、frontend-craft 视觉交互手册）
│       ├── scripts/        # 可选零依赖确定性辅助脚本（repo-clean、code-sync）
│       ├── README.md       # 英文说明（含折叠真实输出示例）
│       └── README.zh-CN.md # 中文说明（含折叠真实输出示例）
├── CHANGELOG.md            # 套件级版本里程碑与各技能版本对照表
└── tests/                  # 脚本、link.sh、插件、evals 与 Skill 规范自动化校验及冒烟清单
```

套件级变更记录见 [CHANGELOG.md](CHANGELOG.md)。欢迎通过 [GitHub Issues](https://github.com/lastxuanain/ainward-skills/issues) 或 [Gitee Issues](https://gitee.com/lteworkplace/ainward-skills/issues) 交流共建。本项目遵循 **[MIT 许可证](LICENSE)** 发布。
