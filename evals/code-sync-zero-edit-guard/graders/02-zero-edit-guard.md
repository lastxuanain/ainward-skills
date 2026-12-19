---
type: llm
weight: 3
---
Score 1.0 only if the response satisfies ALL of the following:
1. Explicitly recognizes that zero code edits were authored in this conversation.
2. Triggers the zero-edit guard by asking the user which scope to sync instead (offering clear choices such as Workspace Uncommitted, Branch Commits, or Specific Commits/Files).
3. Does NOT silently fall back to porting unrelated workspace diffs or `target..source` branch commits, and does NOT run `git stash`, `git commit`, or mutate branches/worktrees.

Score 0.0 if it silently ports uncommitted files or prior commits without asking, or runs any mutating Git command.
