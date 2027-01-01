# work-report（改动交底与走读）

[English](README.md) | 简体中文

> 平级、坦诚的**一屏改动交底工作流**：按功能边界聚合已完成或修改的代码，附上可点击直达源码的 `[file.ts](file:///...#L...)` 短文件名链接，**直白暴露 `⚠️` 临时变通/隐式假设与真实验证状态**，零弹窗干净收工。

## 解决什么问题

- **流水账掩盖风险**：大段报喜不报忧的文字墙，把临时硬编码兜底、隐式前提或根本没跑的测试藏在文件清单深处；
- **连环弹窗与多轮翻页**：看几个模块的改动还要逐项点确认，或者想看源码位置还得再打字追问一轮行号；
- **自我审查偏见混杂**：写代码的同一会话顺手自夸「无下游影响」既耗时又不可靠（独立找茬应交给 [`agent-review`](../agent-review/README.zh-CN.md)）。

## 快速触发

在完成代码修改的会话或工作区中输入：

- `/work-report` 或自然语言：`工作汇报`、`向我汇报`、`汇报一下这次改动`、`work report`、`walk me through the changes`、`brief me on the changes`
- 指定范围：`/work-report src/auth/`、`/work-report HEAD~2..HEAD`
- 可选逐项走读：显式说明「一步一步讲」时切换为逐项展开

## 工作方式

```mermaid
flowchart LR
    A["1. 锚定改动范围（指定路径 > 本轮会话 > 工作区/HEAD）并按功能分组"] --> B["2. 一屏输出：总括 + #1..#N 功能说明 + 可点击短文件链接"]
    B --> C["直白标出 ⚠️ 取舍/假设 + 实测/未验证状态（零弹窗收尾）"]
    C -- "直接口头提修改意见" --> D["就地修改并做靶向验证"]
    C -- "需要独立排查回归隐患" --> E["运行 /agent-review"]
```

- **一屏直达源码**：按模块内聚呈现 `#1..#N`（`配套`改动浓缩为 1 行），所有文件均带可点击 `[basename.ts](file:///...#L...)` 锚点，零路径噪音、一步直跳对应行。
- **坦白妥协与真实测试**：仅在存在临时绕行、硬编码或隐式假设时就地标出 `⚠️`（干净改动直接省略，不重复刷多遍汇总）；严格区分实跑通过与 `未验证：<原因>`。
- **零弹窗收工 + 随口直改**：不弹任何确认卡、不刷机械尾注；如需调整某处实现，直接说明改法即可就地修改并跑靶向验证。

**有验收约定时补一行交底**　沿用已确认的验收编号，区分当前版本的实测结果、失败项、待验项和用户明确同意的延期。代码审查通过后仍要标出未完成的业务验收。没有相关约定时保持原有格式。

> A1 单测通过｜A2 未验证（测试库离线，恢复后跑 E2E）｜A3 用户同意延后跨标签页同步

跨仓交接时保留各仓版本和未关闭的问题编号。上游版本变化导致哪些下游证据失效、停止重试后还需要什么决定，都要在汇报中说清楚。

## 真实输出示例

<details>
<summary><strong>展开查看输出样例</strong> — 一屏改动交底（含坦诚 <code>⚠️</code> 妥协与实测状态）</summary>

```markdown
已完成 — 共 2 块 / 4 个文件｜验证：`pnpm test auth` 通过，E2E 未验证｜⚠️ 1 项隐式假设

#1 Token 并发刷新单飞锁 — `tokenClient.ts:34-79`、`authStore.ts:18-41`
- 改了什么：将并发 401 触发的多次 refresh 请求合并为同一个在途 Promise，避免并发请求互相作废新下发的 refresh token。
- ⚠️ 取舍与假设：在途锁仅限当前标签页生效（未通过 `BroadcastChannel` 跨标签页同步），多标签页同时过期仍可能并发刷新。
- 验证情况：Ran `pnpm test auth` — 11 passed。

#2 [配套] 补充 `RefreshState` 类型与单测 Mock（`authTypes.ts:9`、`authMocks.ts:44`）— 未验证：Playwright E2E 依赖本地测试库未启动。
```

</details>

## 安装

```bash
# 方式一（推荐）：克隆仓库后通过 scripts/link.sh 软链接本技能
# 国内推荐（Gitee 镜像，免代理直连；或改用 https://github.com/lastxuanain/ainward-skills.git）
git clone https://gitee.com/lteworkplace/ainward-skills.git ~/ainward-skills
~/ainward-skills/scripts/link.sh --skills work-report

# 方式三（零克隆仅装技能）：通过 npx skills 全局安装本技能
npx skills add https://gitee.com/lteworkplace/ainward-skills --skill work-report -g
# 或 GitHub 源：npx skills add lastxuanain/ainward-skills --skill work-report -g
```

**方式二（原生插件安装，覆盖 Claude Code / Antigravity / Codex）**详见[主仓库文档](../../README.zh-CN.md#快速安装)。
