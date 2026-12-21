# project-evolution (Proactive Project Evolution & Deep Exploration)

English | [简体中文](README.zh-CN.md)

> A **lightweight, general-purpose, minimal-constraint** skill that shifts an agent from passive prompt-executor to an independent thinking partner for continuous project evolution—surfacing blind spots, latent needs, hidden connections, and non-obvious opportunities, or stress-testing and expanding user ideas from real evidence and whole-project value.

## The Problem

- **Cognitive framing & passive execution**: Users naturally develop blind spots inside day-to-day work, while agents default to waiting for instructions, echoing the stated frame, or flatteringly executing the surface ask;
- **Checklist theater**: Heavy review frameworks and preset analysis dimensions push models toward predictable, generic best-practice laundry lists instead of sharp, non-obvious insights rooted in *this* project;
- **Unbounded risk vs. detached commentary**: Either an agent writes abstract essays that never advance the project, or it silently makes substantive changes without the owner's call.

## Quick Trigger

Explicitly invoked when stepping back to evolve a project or explore a direction (does not hijack narrow routine tasks):

- `/project-evolution` or natural language: `"what am I missing"`, `"explore this idea"`, `"项目演进"`, `"审视项目"`, `"拓展想法"`
- **Open-ended initiative**: `/project-evolution` — let the agent examine the project autonomously and surface what matters most right now
- **Idea-seeded exploration**: `/project-evolution I'm thinking of adding X` — stress-test premises, trace cross-cutting links, and expand or reframe the idea

## First-Principles Design

Built on **minimal necessary constraints**—anchoring stance, judgment, and authorization while deliberately leaving everything else open:

- **Two natural entry points, one continuous purpose**: Works both proactively (discovering unseen problems, latent needs, structural tensions, and high-value opportunities) and collaboratively around user-brought ideas (questioning assumptions, tracing second-order effects, and pushing ideas further).
- **Evidence & whole-project value**: Distinguishes verified facts from hypotheses and unknowns; refuses hollow praise and generic boilerplate; favors fewer, sharper, cross-cutting insights over exhaustive lists.
- **No preset rails**: Deliberately prescribes **no** analysis dimensions, **no** fixed workflow, **no** reasoning path, and **no** output template—adapting naturally to software repos, products, research, writing, workflows, or any other project domain.
- **Clear authorization boundary**: Freely explores, senses, reasons, and runs non-destructive probes; pauses for explicit user confirmation before important decisions or substantive changes (modifying project files/state, shifting core direction/contracts, irreversible or external actions) unless already authorized.

## Example Output

<details>
<summary><strong>Preview real output</strong> — challenging an idea from repository evidence before touching files</summary>

```markdown
User: /project-evolution I'm thinking of adding a weekly status-report generator skill to this repo.

Evidence vs. Premise Check:
- Verified repo reality: permanent skill descriptions currently consume 1,615 / 2,000 chars across 7 tightly scoped software-engineering skills (`test_skills_lint.py:35-36`).
- Structural tension: a generic weekly-report writer sits outside the repo's engineering-lifecycle focus and taxes every session's system-prompt budget while delivering little codebase-grounded differentiation over a plain user prompt.
- Higher-leverage reframe: if the real pain is turning a week of commits/PRs into a factual release or handoff summary without missing shortcuts, consider either (A) extending `work-report`'s commit-range mode (`HEAD~20..HEAD` / `--since="7 days ago"`) with zero new permanent prompt tax, or (B) keeping personal reporting templates out of the core engineering suite.

No files were modified. Which direction fits your real intent?
```

</details>

## Installation

```bash
# Option 1 (Recommended): clone + symlink via scripts/link.sh
git clone https://github.com/lastxuanain/ainward-skills.git ~/ainward-skills
~/ainward-skills/scripts/link.sh --skills project-evolution

# Option 3 (Zero-clone skills only): install globally via npx skills
npx skills add lastxuanain/ainward-skills --skill project-evolution -g
```

For **Option 2 (Native Plugin)** across Claude Code, Antigravity, and Codex, see the [root README](../../README.md#quick-start--installation).
