# plan-review（编码前本意对焦与完整执行方案收敛）

[English](README.md) | 简体中文

> **提案驱动（Proposal-First）、单条自包含**的编码前对焦工作流：动笔前先只读深挖真实源码、上下游调用链与测试脚本，用 AI 自己的 **2–3 句大白话还原真实痛点与目标**（穿透 XY 问题、划清 `Non-Goals`），**默认 1 轮（有硬分歧最多 2 轮）在对话内输出一份可直接独立执行的四要素完整计划**，并在显式确认前严格保持只读。

先追踪用户操作与各个下游出口，再确定改动范围。跨环节变更按场景列出可观察的验收标准，实施后逐项报告实际证据。

## 解决什么问题

- **假性共识与 XY 跑偏**：AI 把表面指令换词复读就猛写，或盲从用户指定的手段（Y）却漏掉真问题（X）与边界控制；
- **连环盘问与含糊半成品方案**：要么把次级细节拆成四五轮多选题逼人连点，要么只给几句轻飘飘的「改某文件等相关模块、跑相关单测」，一开写就漏改调用方或经不起 `/compact` 压缩；
- **未看完整方案就擅自动手**：回答完分歧问题或顺口说了句「对齐完直接改」，AI 就跳过完整计划确认直接改代码。

## 快速触发

显式触发（绝不劫持日常明确的小改动）：

- `/plan-review` 或自然语言：`方案评审`、`需求纠偏`、`对齐需求`、`复述需求`、`in-your-own-words`、`plan review`、`align requirements`
- **仅复述理清**：说「先用你自己的话复述一下，暂不出方案」，输出 2–3 句本意还原与现实提示后零弹窗停下。

## 工作方式

```mermaid
flowchart LR
    A["1. 只读查源码/调用链/构建测试脚本 + 硬分歧过滤"] --> B{"存在真正阻塞的根分歧？"}
    B -- "仅要求复述" --> G["2-3 句大白话本意还原（零弹窗停下）"]
    B -- "0 分歧（默认 1 轮）" --> C["单条消息输出：四要素自包含完整执行计划"]
    B -- "1-2 个根分歧" --> D["Turn 1：本意还原 + 单次问题卡仅问根分歧"]
    D --> C
    C --> E["1 行平文门禁停下 -> 用户确认后按步骤实施并跑验收命令"]
```

- **四要素闭环 + 三条反敷衍红线**（砍空话套话，绝不砍工程闭环；Turn 2 合并已拍板分歧输出单条自包含计划，无缝扛住 `/compact` 或跨 Agent 交接）：
  1. **本意、纠偏与边界**：2–3 句大白话还原 `Problem + Goal`，随后列出可逐字引用的 `Goal` / 已拍板分歧 / `Non-Goals` 边界行（确保与要素 4 一起扛住 `/compact` 并原样交接给 `/agent-review`），架构冲突或重复造轮子时带可点击 `[file.ts](file:///...#L...)` 直指「错在哪 → 后果 → 更优解」；
  2. **全量改动文件与契约清单**：逐一标注 `[新增]/[修改]/[删除]` + 可点击 `[file.ts](file:///...#L...)` 与签名/类型/状态契约变更（**禁写「等相关文件 / 按需改调用方 / 通配符」**）；
  3. **有序执行步骤 `1..N` 与兜底**：按依赖序给出具体改动与异常/边界/兼容/并发保护（**禁止执行期再靠猜**）；
  4. **可执行验收方案**：基于仓库真实脚本给出可复制命令与通过判据，无测试基建则写明具体 CLI/手动验证路径（**禁写「运行相关单测」空话**）。
- **硬性编码前门禁**：完整计划未获确认前严格只读、不落盘 `PLAN*.md` 草稿、不弹多余确认卡（统一以 1 行平文提示收尾）。唯一例外：用户明确声明「不用等我确认」、零阻断分歧且无不可逆步骤；在宿主自带的计划模式（如 Claude Code plan mode）中，宿主的计划审批即视为确认。

## 真实输出示例

<details>
<summary><strong>展开查看输出样例</strong> — 默认 1 轮收敛的四要素完整蓝图（含 XY 纠偏）</summary>

```markdown
**1. 本意、纠偏与边界**
单次导出超 1 万条账单会撞到网关 30s 超时；目标是将 CSV 导出改为异步提交 + 状态轮询下载，且不改查询语义。
- 现实纠偏：不必新引 Redis/BullMQ —— `jobs.ts:18-45` 已有基于 Postgres 的 `enqueueJob()` 异步队列（财务报表正在复用）→ 直接复用，避免新增基础设施依赖。
- Non-Goals：不改 PDF 导出与账单筛选语法。

**2. 全量改动文件与契约清单**
- [修改] `exportRoutes.ts:24-61` — `POST /exports` 改为返回 `202 { jobId }`；新增租户隔离的 `GET /exports/:jobId`。
- [新增] `invoiceExportJob.ts` — 生成 CSV 写对象存储并更新 `export_jobs.status`（`pending | ready | failed`）。
- [修改] `exportRoutes.test.ts:12-88` — 补齐 `202` 入队、跨租户 `404` 与失败态断言。

**3. 有序执行步骤与兜底**
1. 新增 `invoiceExportJob.ts`，按 `(tenantId, requestHash)` 做幂等防重，异常显式落库为 `failed`（严禁静默吞错）。
2. 修改 `exportRoutes.ts` 接入 `enqueueJob("invoice_export", ...)` 并在轮询接口校验租户归属。
3. 补齐 `exportRoutes.test.ts` 正常流、跨租户越权与失败态单测。

**4. 可执行验收方案**
- `pnpm test exportRoutes.test.ts` — 5 条单测全绿。
- `pnpm tsc --noEmit` — 零类型错误。

确认即可按此计划实施，或直接指出微调点。
```

</details>

## 安装

```bash
# 方式一（推荐）：克隆仓库后通过 scripts/link.sh 软链接本技能
# 国内推荐（Gitee 镜像，免代理直连；或改用 https://github.com/lastxuanain/ainward-skills.git）
git clone https://gitee.com/lteworkplace/ainward-skills.git ~/ainward-skills
~/ainward-skills/scripts/link.sh --skills plan-review

# 方式三（零克隆仅装技能）：通过 npx skills 全局安装本技能
npx skills add https://gitee.com/lteworkplace/ainward-skills --skill plan-review -g
# 或 GitHub 源：npx skills add lastxuanain/ainward-skills --skill plan-review -g
```

**方式二（原生插件安装，覆盖 Claude Code / Antigravity / Codex）**详见[主仓库文档](../../README.zh-CN.md#快速安装)。

## 灵感与致谢

本技能由 Ainward 原创编写（MIT 协议）：
- 「用自己的话还原真实痛点与目标让偏差首轮暴露」与「按例外纠偏」受到 Lauren Tan（`@poteto`）在 [`cursor/plugins` (`pstack`)](https://github.com/cursor/plugins/tree/main/pstack)（MIT License）中 `in-your-own-words` 与工程原则的启发；
- 「查事实归 AI、未达成共识前只读不动手」的边界意识受到 Matt Pocock [`mattpocock/skills`](https://github.com/mattpocock/skills)（MIT License）的启发，并结合单条自包含完整执行蓝图重构。
