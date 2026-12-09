# code-sync（语义化代码同步与跨分支移植）

[English](README.md) | 简体中文

> 脚本驱动的语义化跨分支移植流（`v3.0.0`）：通过零第三方依赖的 Python 3 脚本（[`scripts/code_sync.py`](scripts/code_sync.py)）确定性完成离线探测（`--no-optional-locks`）、安全快进/隔离 worktree 准备与白名单校验提交，让 Agent 专注于**工程意图提炼**、**双向并行会话隔离**与**目标架构原生适配**（日常 `git merge / pull / push` 不误触发）。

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
    E --> F["5. 精简结果交付（+ 可选 code_sync.py finish）"]
```

- **确定性 Git 外壳 + AI 语义移植**：[`scripts/code_sync.py`](scripts/code_sync.py)（零第三方依赖，需 `git` + `python3`）分别承担 `sense`（全程 `--no-optional-locks`，不污染并行 worktree `.git/index` 修改时间）、`prepare`（安全 `merge --ff-only`/`git fetch .` 快进、保护已挂载脏 worktree、拦截残留同名临时目录、绝不擅自 `git stash`）与 `finish`（仅提交声明的白名单文件并无 `--force` 移除临时 worktree）。
- **双向并行硬隔离**：同步“本次对话的改动”时仅提取本会话真实修改/提交（零编辑时主动提醒确认，绝不静默扫 `target..source` 兜底）；目标端仅读相关文件的最新快照与直接调用方，不泛扫并行提交历史，不碰无关脏文件。
- **精炼透明交付**：随改动规模自适应输出篇幅，附可点击短文件名定位与真实测试状态（临时目录缺依赖跳测时如实说明并给出复跑命令；涉及复杂语义重写时提示可按需运行 [`/agent-review`](../agent-review/README.zh-CN.md)）。

## 安装

```bash
# 方式一：通过 npx skills 全局安装本技能
npx skills add lastxuanain/ainward-skills --skill code-sync -g

# 方式二：克隆仓库后通过 link.sh 软链接本技能（详见根目录 README）
git clone https://github.com/lastxuanain/ainward-skills.git ~/ainward-skills
~/ainward-skills/scripts/link.sh --skills code-sync
```
