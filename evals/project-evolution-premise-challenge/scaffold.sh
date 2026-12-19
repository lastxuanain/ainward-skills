#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

mkdir -p tests skills/plan-review skills/work-report skills/agent-review skills/code-sync skills/repo-clean skills/frontend-craft skills/project-evolution

cat <<'EOF' > README.md
# Engineering Skills Suite

Low-cognitive-load, codebase-grounded Agent Skills for software engineering:
1. project-evolution — proactive project evolution
2. plan-review — pre-code alignment and execution blueprint
3. work-report — 1-screen code change walkthrough
4. agent-review — isolated read-only 3D regression audit
5. code-sync — semantic cross-branch porting
6. repo-clean — deterministic worktree & branch cleanup
7. frontend-craft — product UI craft & state guardrails
EOF

cat <<'EOF' > tests/test_skills_lint.py
# Permanent system-prompt description budgets enforced in CI.
MAX_BUDGET_DESC_PER_SKILL = 300
MAX_BUDGET_DESC_TOTAL = 2000
# Current 7 skills consume 1,615 / 2,000 chars (80.8% of total budget).
EOF

git add -A
git commit -q -m "feat: baseline engineering skills suite"
