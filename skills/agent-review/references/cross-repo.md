# Joint review of independent Git repositories

Use this procedure in the main session for a change that crosses repository
boundaries. Keep the working record in the conversation. A single review
round covers the whole change, even when several providers or consumers move.

## Establish the Repository Matrix

1. Start with the requested roots and scope. Follow manifests, lockfiles,
   schemas, generated clients, routes and imports to determine which producer
   version each consumer actually uses. A sibling SDK checkout alone does
   not prove the app loads it. Do not crawl unrelated sibling directories.
2. For each root record its stable ID, exact path, comparison base, reviewed
   target, relevant paths, and affected acceptance IDs. Resolve a requested
   branch or range to commits. Use the pre-change HEAD as base for uncommitted
   work. An unchanged dependency can use its pinned HEAD as its own base.
   Keep unknown bases or inaccessible roots visible as unverified.
3. Record directed edges from producer to consumer with evidence (a file
   and symbol, resolved package version or route), the contract carried,
   and the criteria it affects. Include unchanged consumers and intermediate
   adapters. Preserve discovered paths separately from confirmed criteria.

## Read the versions

For live worktrees run the bundled [read-only probe](../scripts/review_state.py)
before dispatch, after checks, after authorized edits and before final
acceptance. Combine coincident checks. Use the actual skill directory and
local refs. For example, with the SDK unchanged at its current HEAD and the
API compared with the agreed local release tag, run

```bash
python3 -B "<skill-dir>/scripts/review_state.py" \
  --repo api "/path/to/api" release --repo sdk "/path/to/sdk" HEAD \
  --repo app "/path/to/app" HEAD --edge api sdk --edge sdk app
```

- Keep the resolved `base` SHAs fixed on subsequent calls. Add a
  `--prior ID STAMP` per previously observed repo using the returned `stamp`.
  Retain all required roots. Include newly discovered edges and check removed
  edges against the previous graph. A stamp binds root, base, HEAD, dirty
  fingerprint and direct provider IDs. The probe writes no files.
- `dirty` covers the index, Git-visible working changes and non-ignored
  untracked files. Ignored build outputs, installed dependencies and remote
  deployments need separate version evidence when relevant. For historical
  targets inspect the exact objects with read-only Git commands and record
  their SHAs. Never attribute live checkout tests to a different revision.
- On first observation `recheck` includes every root. On comparison it
  includes changed, new and unavailable roots plus transitive consumers.
  Exit 1 includes `unavailable` reasons and any readable versions. A missing
  tool, unreadable root, invalid invocation or missing pin leaves affected
  coverage unverified. Continue available static checks. Do not fetch,
  switch worktrees or install dependencies to resolve the gap.

## Dispatch and reconcile

Pass the Repository Matrix, objective edge evidence, the probe path and
version inputs with the ordinary packet. Give one fresh reviewer the joint
scope. Never include author conclusions, attempt counts or prior test
outcomes in the packet. In Round 2 include the open findings, fix deltas
by repo, affected edges and controls. Retain other roots as version context.

Invalidate evidence on changed paths and dependent checks in `recheck`,
including unchanged consumers. Revisit the relevant contract on both sides
of each edge. Preserve unrelated results only with evidence of independence.
For unexpected drift, report old and new versions and recheck the affected
paths at a stable set of revisions. If the target keeps moving or scope is
unclear, leave those checks open. A fresh stamp alone cannot restore evidence.

## Joint acceptance

Merge findings by trigger and contract under one stable ID across repos.
For each required check record the version set, edge path, shared input or
identity, expected and observed output, evidence level and remaining gaps.
Probe rejection and an unchanged control. Keep per-repo checks distinct from
tests that actually cross the boundary.

- Any active P0/P1 keeps the joint code verdict at `Changes Requested`.
- A demonstrated mismatch fails its criterion. Missing, stale, mock-only or
  partial evidence leaves any required stronger check open with the next step.
  Explicit non-P0 deferrals remain separate from passes and failures.
- Claim joint acceptance only when all required, non-deferred checks have
  current evidence at the agreed level for the same version set and no
  blockers remain. Carry the versions, IDs, deferrals and open checks into
  the handoff. A set of local passes alone cannot establish joint acceptance.
