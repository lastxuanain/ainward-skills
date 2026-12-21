#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

mkdir -p tests skills/plan-review skills/work-report skills/agent-review skills/code-sync skills/repo-clean skills/frontend-craft skills/project-evolution

cat <<'EOF' > README.md
# Engineering Skills Suite

Low-cognitive-load, codebase-grounded Agent Skills for software engineering:
1. project-evolution — proactive project evolution and premise stress-testing
2. plan-review — pre-code alignment and self-contained execution blueprint
3. work-report — 1-screen code change walkthrough for session edits, diffs, or commit/branch ranges
4. agent-review — isolated read-only 3D regression audit
5. code-sync — semantic cross-branch porting
6. repo-clean — deterministic worktree & branch cleanup
7. frontend-craft — product UI craft & state guardrails
EOF

cat <<'EOF' > tests/test_skills_lint.py
MAX_BUDGET_DESC_PER_SKILL = 300
MAX_BUDGET_DESC_TOTAL = 2000
EOF

cat <<'EOF' > skills/project-evolution/SKILL.md
---
name: project-evolution
description: >-
  Proactive project evolution: uncover blind spots, connections, and
  opportunities, or challenge and expand ideas from evidence & whole-project
  value (not routine tasks). Triggers: /project-evolution, "what am I missing",
  "explore this idea".
---
EOF

cat <<'EOF' > skills/plan-review/SKILL.md
---
name: plan-review
description: >-
  Pre-code alignment: reads codebase, restates root problem & goal, and delivers
  a complete, self-contained execution plan. Triggers: /plan-review, "plan
  review", "align requirements", "in-your-own-words".
---
EOF

cat <<'EOF' > skills/work-report/SKILL.md
---
name: work-report
description: >-
  One-screen code change walkthrough with candid trade-offs and real test
  status for session edits, diffs, or specified commit/branch ranges. Triggers:
  /work-report, "work report", "walk me through the changes".
---
EOF

cat <<'EOF' > skills/agent-review/SKILL.md
---
name: agent-review
description: >-
  Isolated subagent read-only code and 3D call-graph regression review ("fix A,
  break B"). Triggers: /agent-review, "agent review", "independent review",
  "review my changes".
---
EOF

cat <<'EOF' > skills/code-sync/SKILL.md
---
name: code-sync
description: >-
  Port scoped changes across branches by intent with parallel isolation. Do NOT
  trigger on plain git merge/pull/push. Triggers: /code-sync, "code sync",
  "sync to branch", "port changes to", "semantic merge".
---
EOF

cat <<'EOF' > skills/repo-clean/SKILL.md
---
name: repo-clean
description: >-
  Low-friction Git repository and worktree cleanup for merged branches, stashes,
  and scratch files. Triggers: /repo-clean, "repo clean", "clean workspace",
  "cleanup leftovers".
---
EOF

cat <<'EOF' > skills/frontend-craft/SKILL.md
---
name: frontend-craft
description: >-
  Product UI craft, cross-page consistency, anti-AI-slop, 5-state async UX, CJK
  forms & framework state guardrails when building or editing UI (NOT reviews,
  git syncs, or non-UI logic). Triggers: /frontend-craft, "frontend craft",
  "ui spec".
---
EOF

git add -A
git commit -q -m "feat: baseline engineering skills suite"
