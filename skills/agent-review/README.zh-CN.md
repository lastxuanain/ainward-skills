# agent-review（全链路独立代码审查）

[English](README.md) | 简体中文

> 基于**独立只读子 Agent** 的全链路代码与三维调用图回归审查工作流（`v2.7.0`）：剥离写代码会话的确认偏见，沿上游调用方、下游副作用与横向公共复用排查「修 A 坏 B」与疑似漏改文件；无问题 **最多 3 行极简收工**，发现 `P0/P1` 阻断项带可点击 `[file.ts](file:///...#L...)` 证据直指要害并提供一键修复与两轮收敛闭环。内置由 [`references/reviewer-charter.md`](references/reviewer-charter.md) 单源同步的五宿主只读子 Agent 适配器：Antigravity（[`../../agents/agent-review.md`](../../agents/agent-review.md)）、Claude Code（[`../../hosts/claude/agents/agent-review.md`](../../hosts/claude/agents/agent-review.md)）、Codex（[`../../hosts/codex/agents/agent-review.toml`](../../hosts/codex/agents/agent-review.toml)，OS 级 `read-only` 沙箱）、OpenCode（[`../../hosts/opencode/agents/agent-review.md`](../../hosts/opencode/agents/agent-review.md)）与 Cursor（[`../../hosts/cursor/agents/agent-review.md`](../../hosts/cursor/agents/agent-review.md)，`readonly: true`）。

分别检查代码契约、用户操作和相邻功能回归；明确要求全链路验收时，即使代码审查通过也要列出各场景的证据与盲区。跨轮修复采用 **R1 全链路首审（`Mode: Full Audit`）→ R2 定向复审（`Mode: Fix-Verification`，保留 `P0` 逃生阀并尊重用户显式豁免项）→ 后续定向验收与 `/work-report` 残留风险交接**，避免历史存量缺陷或低概率边缘项引发无限循环。

## 解决什么问题

- **自己审自己 + 只看局部 `git diff`**：顺着刚写完代码的思维惯性放行跨层字段漂移、`catch` 静默吞错返空，以及改公共组件带坏兄弟业务的「修 A 坏 B」回归；
- **无论有无问题都刷八股长文**：哪怕一切正常 `Pass`，也打印大段兼容文件清单与方法论黑话；
- **审出阻断项后干停**：列出缺陷却缺少顺滑的一键修复闭环。

## 快速触发

在提交代码、发起 PR 前或完成复杂改动后输入：

- `/agent-review` 或自然语言：`审查一下`、`独立审查`、`独立代码审查`、`agent review`、`independent review`、`review my changes`
- 指定范围或关注点：`/agent-review src/order/ 重点看状态流转与权限边界`、`/agent-review HEAD~1`

## 工作方式

```mermaid
flowchart LR
    A["1. 触发 /agent-review（剥离作者自辩上下文）"] --> B["2. 派发独立只读子 Agent（按改动性质自适应深度）"]
    B --> C["三维调用图展开（上游 + 下游 + 横向复用）& 5 维核查"]
    C --> D{"是否存在 P0/P1 阻断项？"}
    D -- "Pass / 仅 P2 建议" --> E["<=3 行极简结论 / P2 清单（零弹窗收工）"]
    D -- "存在 P0/P1 阻断项" --> F["单步确认卡：一键修复并验证 / 连同 P2 修复 / 暂不改"]
```

- **零污染隔离、无历史会话派生、逐字验收契约与只读沙箱降级**：`SKILL.md` 仅保留主会话派发规则，将第二人称审查宪章隔离至 [`references/reviewer-charter.md`](references/reviewer-charter.md)（仅在无原生适配器回退路径按需懒加载），并显式要求全宿主创建无继承历史的全新子 Agent（含 Codex `spawn_agent` 传入 `fork_turns: "none"` / `fork_context: false`）。仅向子 Agent 传递客观改动范围；若本会话存在用户已确认的计划/spec（如 `/plan-review`、宿主 plan mode 或外部 spec 文件），**逐字引用**用户确认的验收契约（`Goal`、分叉结论、`Non-Goals` 与约定验收命令/标准，经历 `/compact` 缺失的字段必须标为 `Unconfirmed (compacted/unavailable)`，严禁二次改写或夹带实现步骤与作者理由；即便用户提示词中夹带了作者自辩、安全性背书或“单测已全通过”声明也一律剥离）。明确反锚定原则：违背 `Non-Goals` 或偏离目标定为 `P1`，计划绝非安全上限；遇到 OS 级只读沙箱（如 Codex `sandbox_mode = "read-only"`）阻断临时目录/缓存写入时，不误报为代码缺陷，直接记为 `Not verified: <command> — read-only sandbox blocked temp/cache writes` 并完成全链路静态三维审查。
- **极简高信噪比输出**：`Pass` 最多 3 行零弹窗收工；确证缺陷按 `P0/P1/P2` 附可点击 `[file.ts](file:///...#L...)` 锚点说明触发路径与修法，未证实怀疑严格归入 `[推测]` 盲区，绝不虚报测试通过。
- **按需闭环与两轮收敛**：仅在出现真实 `P0/P1` 阻断项时提供单步修复卡（无关历史存量 `Pre-existing` 与未约定低概率边缘项不触发阻断），并支持“仅修复确认的核心阻断项，其余显式放行/延后”；局部小修直接靶向验证，跨文件/架构级修复最多复派一轮 `Mode: Fix-Verification`（仅核验上一轮问题闭环、修复增量回归半径与用户逐字豁免项，保留 `P0` 逃生阀），收敛后转定向验收并衔接 `/work-report` 留痕。

## 真实输出示例

<details>
<summary><strong>展开查看输出样例</strong> — 3 行极简 <code>Pass</code> 与检出 <code>P0/P1</code> 回归报告</summary>

**无问题 `Pass`（零弹窗，最多 3 行）：**
```markdown
审查结论：Pass — 已核查 `discount.ts` 及其 3 处上游结算/开票调用方与公共金额舍入工具，契约与边界完全兼容。
验证状态：Ran `pnpm test pricing`（18 passed）与 `pnpm tsc --noEmit`。
盲区说明：未提供优惠券叠加优先级需求文档，未核验业务优先级规则。
```

**检出阻断项（`Changes Requested` + 单步修复卡）：**
```markdown
**审查结论**：Changes Requested (含 P0/P1 阻断项) — `parseAmount()` 改为空字符串抛错后，导致横向复用的批量 CSV 导入链路崩溃。

**确认的问题**
[#1] [P0] 公共工具改为抛错导致兄弟模块「修 A 坏 B」回归
- 位置：`money.ts:41-53` → 调用方 `csvImporter.ts:88`
- 触发与影响：CSV 导入可选折扣列留空时传入 `""`，改动前返回 `0`，改动后抛出 `InvalidAmountError` 直接中断整批导入任务。
- 修复方向：在 `csvImporter.ts:88` 调用前拦截空单元格，或为 `parseAmount()` 显式增加 `allowEmpty` 参数。

**盲区与验证状态**
- 已运行 `pnpm test checkout`（通过）；未验证：`csvImporter.test.ts` 尚无空单元格用例。

[单步修复卡：(Recommended) 一键修复全部 P0/P1 问题并验证 / 连同 P2 建议一并修复 / 暂不改代码，我自行处理]
```

</details>

## 安装

```bash
# 方式一（Claude Code / Codex / OpenCode / Cursor 推荐）：克隆并同步软链接技能及原生只读子 Agent
# 国内推荐（Gitee 镜像，免代理直连；或改用 https://github.com/lastxuanain/ainward-skills.git）
git clone https://gitee.com/lteworkplace/ainward-skills.git ~/ainward-skills
~/ainward-skills/scripts/link.sh --skills agent-review

# 方式三（仅装技能 — 无宿主子 Agent 文件，按需懒加载 references/reviewer-charter.md 走回退路径）：
npx skills add https://gitee.com/lteworkplace/ainward-skills --skill agent-review -g
# 或 GitHub 源：npx skills add lastxuanain/ainward-skills --skill agent-review -g
```

**方式二（原生插件安装）**——含 Antigravity 根 `agents/agent-review.md`（直接克隆或 `~/.gemini/config/plugins.json`）与 Claude Code 的 `ainward-skills:agent-review`——详见[主仓库文档](../../README.zh-CN.md#快速安装)。
