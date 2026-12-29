# frontend-craft（Design-Engineer UI 视觉与交互生成工艺）

[English](README.md) | 简体中文

> 聚焦 UI 视觉与交互生成的 Design-Engineer 工艺 Skill（`v3.1.0`），配合按需懒加载实操手册 [`references/design-craft-playbook.md`](references/design-craft-playbook.md)。彻底剥离纯前端工程分层与 Google Web 底层 API 说教，将模型注意力集中在**强年轻化视觉主次与焦点强化、现代表面/控件工艺与去旧后台组件库默认味（Anti-Legacy-UI-Kit）、按风险分级的二次弹窗、利落商业微文案、年轻化弹簧触发器微交互、校准版去 AI 模板味、桌面/移动端实页验收**，同时守住用户可感知的交互底线（异步五态、中文输入法防误提交与 1 行微调克制）。

## 触发与边界

- **自动生效**：新建、重设计或视觉/交互打磨多元素 Web 页面、布局、二次弹窗、微文案与关键交互控件时自动生效。
- **显式口令**：`/frontend-craft`、`前端规范`、`UI 规范`、`视觉交互`、`去 AI 味`、`frontend craft`、`ui spec`。
- **严格非目标边界**：**绝不劫持**只读代码审查（`/agent-review`）、跨分支同步（`/code-sync`）、纯非 UI 逻辑与后端/脚本配置；**局部微调**走轻量原地模式（明确禁止读取 `references/design-craft-playbook.md`、不做全仓扫描、严禁顺手改写未触碰的历史代码）。
- **仓库约定优先（但绝不照搬陈旧组件库皮肤）**：用户明确指令 > 仓库既有设计系统（品牌色、语义 Token、组件架构）> 本技能。当用户要求对存量页面/弹窗做“UI 优化 / 视觉升级 / 视觉稿预览”时，必须主动升级老旧 AntD/Element/MUI 默认样式，不得退化成只改文案和字色的保守微调。

## 工作方式

```mermaid
flowchart LR
    A["1. 按粒度分层侦察 (微调秒改 vs 按需加载 references/design-craft-playbook.md)"] --> B["2. 默认强年轻化视觉主次与强化 (显式传统后台切紧凑档)"]
    B --> C["3. 风险分级二次弹窗、利落微文案与弹簧触发器交互"]
    C --> D["4. 五态/CJK 交互底线 + 实页桌面/移动端验收与设计决策交付"]
```

### 核心工艺速览

- **视觉主次与强年轻化默认**：除非明确要求做传统中后台（此时切入紧凑台账档位，保留空值 `—`、`tabular-nums` 与右侧固定操作列），默认采用**强年轻化 / 强表达的现代商业软件质感**——鲜明视觉反差、每屏/每弹窗锁定唯一主视觉锚点、主/次/辅助三层权重明确拉开、按实际任务选列表/工作台/分栏/画布，拒绝满屏等大卡片网格。
- **现代表面控件工艺与去旧 ERP 组件库味（Anti-Legacy-UI-Kit）**：只改短文案、弱化灰字和留一个红按钮依然是 2018 旧后台观感。要求对触碰到的弹窗、表单与按钮做真实视觉升维：轻度毛玻璃遮罩 + `1px` 细外描边 + 同心圆角、内凹输入底色与独立浅色底栏（告别白底套白框套白按钮）、软底语义图标徽章或干净无图标对齐头部（拒绝裸图标造成副标题歪缩进与中英半角 `?` 混用）、`resize: none` 输入框 + 具体 `placeholder` + 框内 `tabular-nums` 计数 + 审批等高频场景快捷原因短标签、必填为空时弱化/禁用主红按钮，并彻底干掉 AntD 双字中文空格按钮（`取 消` → `取消`）。
- **二次弹窗风险分级与利落商业微文案**：可撤销操作（归档/收藏/轻删）直接生效 + 轻盈 `Undo Toast` 不弹打断窗；局部轻确认优先用**锚定气泡 `Popover` 或按钮就地变形二次点击**；高危/不可逆操作才出居中二次弹窗（标题直述对象与后果、1–2 句写清影响、弱化取消 vs 高对比危险态动作动词按钮、安全默认焦点、宽稳态 `Pending` 锁）；复杂预览/`> 5` 字段用 `100dvh` `Drawer`/`Sheet`。按钮写具体动作动词（如「永久删除」「发送邀请」），彻底告别模糊「确定」与 AI 营销废话。
- **年轻化触发器微交互与校准版去 AI 味**：积极在主 CTA、分段切换、悬浮操作栏、收藏/切换与弹层进出等焦点触发器上使用 CSS 弹簧曲线（`linear()` / `cubic-bezier(0.22, 1.2, 0.36, 1)`）或 Motion 弹簧（滑动激活指示器、`:active` 按压回弹、宽稳态 `Idle -> Pending -> Done` 变形），高频表格/输入保持干脆即时并严守 `prefers-reduced-motion`。严格区分「强表达质感」与「廉价 AI 塑料感」（拒绝默认紫蓝霓虹渐变、无意义全屏玻璃拟态、发光/三层套娃卡片、单行多胶囊、营销口号与 Emoji 图标）。
- **依赖纪律与用户可感知交互底线**：存量项目复用现有技术栈与组件、零擅自加包（原生 CSS 弹簧曲线做到位，需加新库先请示）；0→1 新项目默认推荐 `React + Base UI / shadcn/ui + Motion`，引入开源组件前查真实源码、官方文档与许可证（`Remotion` 仅限视频与产品演示）。保留完整交互态与异步五态（`Loading / Empty / Error / Overflow / Pending`，严禁 `catch { return []; }` 吞错）及中文输入法回车守卫（`isComposing || keyCode === 229`）。
- **能力自适应研究、实页验收与决策交付**：0→1 整页先做好代表性页面再扩系统；具备联网能力时可速览 2–3 个真实商业参考（`refero.design`、`mobbin.com`、`raunofreiberg.com/craft`、`motion-primitives.com`、`animate-ui.com`、`reactbits.dev`）；具备预览与浏览器/DevTools 工具时硬性要求桌面+移动端真实走查操作验收（无浏览器环境如实标 `Not verified`，严禁靠静态代码宣称完成）；非微调任务附精炼未指定设计决策、理由与备选方案。

## 真实输出示例

<details>
<summary><strong>展开查看输出样例</strong> — 强年轻化视觉主次、风险分级确认、弹簧触发器与设计决策交付</summary>

```markdown
需求：新建工作区设置页 `WorkspaceSettingsPage.tsx`，包含公开/团队/私密可见性切换、可撤销归档，以及危险区永久删除工作区。

落地的视觉与交互工艺（复用仓库 `PageShell` 与语义 Token，零擅自加包）：
- 视觉主次与强化：以「可见性切换」作为首屏唯一核心操作锚点，工作区成员/项目数用 `·` 分隔弱化退居辅助层，底部危险区通过独立边界与高对比危险态主按钮明确隔离，无等大卡片堆砌与 AI 营销废话。
- 二次弹窗分级与商业微文案：
  - 归档工作区（可撤销）：点击即生效 + 底部轻盈 `Undo Toast`（「已归档工作区」+「撤销」），不弹打断式确认窗。
  - 永久删除工作区（高危不可逆）：居中二次弹窗，标题直述对象与后果「永久删除「Studio Core」？」，1 句说明不可恢复范围，弱化「保留工作区」（默认安全焦点）与高对比红色实心「永久删除」拉满主次，提交期宽稳态锁定防抖动。
- 年轻化触发器微交互：可见性分段切换使用 CSS 弹簧曲线（`cubic-bezier(0.22, 1.2, 0.36, 1)`）驱动滑动激活指示器并配 `:active` 按压缩放反馈，在 `prefers-reduced-motion` 下平滑回退瞬时切换。
- 实页验收：`Not verified: live browser / viewport check（当前离线环境未启动本地预览与浏览器工具）`。

**设计决策记录**
- **归档反馈**：选「立即生效 + Undo Toast」而非居中确认窗（备选弃用：对可撤销操作弹模态框徒增打断摩擦）。
- **切换动效实现**：用原生 CSS 弹簧曲线替代新增 `motion` 依赖（备选弃用：存量仓库未获批准不应擅自改 `package.json`）。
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
