# frontend-craft（前端视觉一致性、去 AI 味与工程交互护栏）

[English](README.md) | 简体中文

> 纯离线、单文件高信噪比的产品 UI 工艺与工程交互护栏 Skill（`v2.2.0`）。按改动粒度自适应执行**存量侦察**，支持 **B2B 高密度台账、`100dvh` 双栏工作台与品牌/C 端**密度路由，根除「散装缝合怪」与「AI 廉价塑料感」，落地**异步视图五态必全、中文输入法防误提交表单与 React / Vue / Svelte 状态边界**——底层 Web 平台 API 与浏览器回退细节交由官方 `modern-web-guidance` 等技能互补，零重复说教、零越界劫持。

## 触发与边界

- **自动生效**：新建、重设计或重构多元素 Web 页面、布局壳、数据表格、表单、弹窗或 Design Tokens 时生效。
- **显式口令**：`/frontend-craft`、`前端规范`、`UI 规范`、`去 AI 味`、`frontend craft`、`ui spec`。
- **严格非目标边界**：**绝不劫持**只读代码审查（`/agent-review`）、跨分支同步（`/code-sync`）、纯非视觉 TS/状态工具逻辑与后端/脚本配置；**局部样式/文案微调**走轻量模式（直接对齐当前文件上下文、不做全库侦察，严禁顺手改写或拆分未触碰的历史代码）。
- **仓库约定优先**：用户明确指令 > 仓库规则与既有约定 > 本技能；各项禁令是新建/重构代码的默认值，不是去「纠正」仓库刻意选择的理由。

## 工作方式

```mermaid
flowchart LR
    A["1. 按粒度存量侦察 (文件内微调 vs Token + 布局壳 + 公共组件 + 1 兄弟页)"] --> B["2. 密度路由与唯一复合契约 (B2B / 100dvh 工作台 / 品牌)"]
    B --> C["3. 三级 Token 与去 AI 塑料感红线"]
    C --> D["4. 异步五态、中文表单与框架状态边界"]
```

### 核心护栏速览

- **跨页对齐与复合组件契约**：优先复用/扩展现有 `PageShell`、唯一 `DataTable`（空值统一 `—`、金额/数量/百分比/时间右对齐且 `tabular-nums`、右侧固定操作列超 3 项折叠进 `⋯`）、`Dialog`（`≤ 5` 项短表单/确认）与 `Drawer`（`> 5` 项编辑/预览/日志）及全局单一 `StatusBadge` 语义映射；单列表单限宽 `640px–800px`，B2B 列表禁放大号指标卡把表格挤出首屏，非对称 CSS Grid 强制 `minmax(0, ...)` 防宽内容撑破视口。
- **三级 Token 与去 AI 味红线**：严守 `Primitive -> Semantic -> Component` 单向变量与 `@layer`（单一中性灰阶 + `90 / 8 / 2` 配比）；硬性拦截蓝紫霓虹渐变、高饱和发光/多层套娃卡片、单行堆砌多个彩色胶囊、魔法色值/像素以及拿 Emoji（`🚀✨`）充当 UI 图标。
- **异步五态与中文表单实战**：强制覆盖 `Loading`（骨架屏/`keepPreviousData`，禁筛选翻页全屏遮罩转圈）、双场景 `Empty`（首次创建引导 vs 清空筛选）、局部 `Error` + `Retry`（严禁 `catch -> return []` 吞错伪装空数据）、`Overflow`（`min-w-0` + `truncate`）与 `Pending` 防连点回滚；执行失焦延迟报错（`:user-invalid`，禁开屏满眼飘红）、React/原生通用中文输入法回车防误提交（`(e.nativeEvent?.isComposing ?? e.isComposing) || e.keyCode === 229`）、脏表单离开拦截，以及 `<button type="button">` / `<a href>` + 纯图标 `aria-label` 语义。
- **框架状态边界与平台分工**：严守 `pages -> features -> ui` 单向依赖、服务端缓存与客户端 store 分离、列表筛选/排序/分页/Tab 同步 URL 参数、渲染期同步计算派生状态（禁 `useEffect`/`watch` -> `setState` 镜像同步）与搜索 `AbortSignal` 竞态保护；底层 HTML/CSS/DOM API 与浏览器回退交由已启用的官方 Web 平台技能（如 `modern-web-guidance`）负责，仅保留极简离线兜底（`<dialog>.showModal()`、`popover`、`@container`、`prefers-reduced-motion`）。

## 真实输出示例

<details>
<summary><strong>展开查看输出样例</strong> — 按粒度侦察 + B2B 列表五态与中文输入法表单护栏</summary>

```markdown
需求：新建订单列表页，支持关键词搜索、状态筛选与快速备注弹窗。

基于仓库既有 Token 与组件基建落地的核心护栏：
- 存量复用：复用现有 `PageShell`、`DataTable` 与全局单一 `ORDER_STATUS_TONE` 映射（`statusMap.ts:12`），未另起炉灶堆砌新卡片壳或第二套图标库。
- 密度与契约（B2B 高密度）：顶部采用单行筛选条保证表格首屏可见；金额与时间列右对齐并启用 `tabular-nums`，空值统一渲染弱化 `—`；备注表单 `≤5` 项选用居中 `Dialog`。
- 异步五态完整覆盖：
  - Loading：首屏等高骨架屏，切换筛选/翻页通过 `keepPreviousData` 保持原列表可见（禁全屏遮罩转圈）。
  - Empty：区分首次空态（引导创建）与零匹配空态（一键「清空筛选」）。
  - Error：内联错误条 +「重试」并保留当前筛选条件（严禁 `catch { return []; }` 伪装空数据）。
  - Overflow：客户邮箱与备注列加 `min-w-0` + `truncate` 防撑破列宽。
  - Pending：提交中锁按钮（`aria-busy`）且宽度不抖动。
- 中文输入法与状态边界：回车提交严格校验 `(e.nativeEvent?.isComposing ?? e.isComposing) || e.keyCode === 229` 防拼音上屏误提交；筛选/分页同步至 URL 查询参数，搜索请求挂载 `AbortSignal` 防竞态覆盖。
```

</details>

## 安装

```bash
# 方式一（推荐）：克隆仓库后通过 scripts/link.sh 软链接（纯后端环境可加 --exclude frontend-craft）
# 国内推荐（Gitee 镜像，免代理直连；或改用 https://github.com/lastxuanain/ainward-skills.git）
git clone https://gitee.com/lteworkplace/ainward-skills.git ~/ainward-skills
~/ainward-skills/scripts/link.sh --skills frontend-craft

# 方式三（零克隆仅装技能）：通过 npx skills 全局安装本技能
npx skills add https://gitee.com/lteworkplace/ainward-skills --skill frontend-craft -g
# 或 GitHub 源：npx skills add lastxuanain/ainward-skills --skill frontend-craft -g
```

**方式二（原生插件安装，覆盖 Claude Code / Antigravity / Codex）**详见[仓库根目录 README](../../README.zh-CN.md#快速安装)。

## 许可证

遵循仓库根目录 [MIT 许可证](../../LICENSE)。
