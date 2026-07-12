---
status: verified
change_id: minipowers-adapter
design_revision: 2
revision: 4
---

# Minipowers Adapter Implementation Plan

## Source

Implements frozen `implement-design.md` revision 2.

## Dependency Graph

One independently mergeable Batch. Tests are written before implementation.

## Batch B-01

```yaml batch-metadata
id: B-01
parallel_group: null
depends_on: []
files:
  - .codex-plugin/plugin.json
  - docs/changes/minipowers-adapter/implement-design.md
  - docs/changes/minipowers-adapter/implement-plan.md
  - scripts/ink-harness
  - skills/ink-harness/SKILL.md
  - skills/ink-harness/references/minipowers-adapter.md
  - skills/ink-harness/references/agent-contracts.md
  - skills/ink-harness/references/evidence-rules.md
  - skills/ink-harness/references/review-gates.md
  - skills/ink-harness/references/lifecycle.md
  - skills/ink-harness/scripts/common.py
  - skills/ink-harness/scripts/build_minipowers_task_brief.py
  - skills/ink-harness/scripts/route_phase.py
  - skills/ink-harness/tests/test_minipowers_adapter.py
  - skills/ink-harness/tests/test_launcher.py
  - skills/ink-harness/tests/test_router.py
interfaces:
  - ink-harness minipowers-brief CLI
  - Minipowers Adapter contract
schema_changes: []
schema_dependencies: []
config_changes: []
config_dependencies: []
acceptance_criteria: [AC-MP-01, AC-MP-02, AC-MP-03, AC-MP-04, AC-MP-05, AC-MP-06, AC-MP-07, AC-MP-08]
order_independent: true
execution:
  pr: "not_applicable: local repository has no remote"
  commit: 35bc5e8
  review: "independent Code Review Agent approved; no Critical, Important, or Minor findings"
  ci: "local Pre-Merge Gate: 149 tests, compileall, Design/Plan/Skill/Plugin validators, diff-check"
```

### Goal

Add a deterministic, optional Minipowers method adapter without changing Minipowers core.

### Acceptance Criteria

- `AC-MP-01`
- `AC-MP-02`
- `AC-MP-03`
- `AC-MP-04`
- `AC-MP-05`
- `AC-MP-06`
- `AC-MP-07`
- `AC-MP-08`

### Files And Boundaries

Modify only the Ink-Harness plugin files listed in Batch metadata. Treat `/Users/macbookpro/.codex/minipowers` as read-only.

### Interfaces

Add `ink-harness minipowers-brief --project-root <root> --change-id <id> --batch-id <id> --worktree <absolute-path> --implementation-agent <agent-id>`. Create one immutable Markdown brief at the canonical Ink Batch run path. Identical rebuilds are idempotent; rebinding and cross-Batch worktree or branch reuse are rejected. Brief creation and lifecycle ledger writes share a lock and active-binding registry under Git's common directory, so linked worktrees coordinate through one repository-level critical section without dirtying project worktrees. Batch completion releases its registry binding.

### Verification

Write `test_minipowers_adapter.py` first and observe failures for the missing script and contract. Run the focused tests until green, then run all Ink-Harness tests, `compileall`, Skill validation, Plugin validation, and a temporary Git repository integration test. Do not run any miniapp build.

### Documentation Impact

Update Ink-Harness Skill and reference contracts. Do not create or modify Minipowers documents or source files.

### Risk And Rollback

Low-risk pure plugin change. Roll back with a revert commit and reinstall the previous cachebuster.

### Execution Record

Implementation completed in commit `35bc5e8` on `codex/minipowers-adapter`. TDD covered task-brief generation, immutable Batch binding, repository-common locking and registry coordination across linked worktrees, dependency and lifecycle checks, failure rollback, and Batch completion release. Independent Code Review Agent approved the final diff with no remaining findings. The repository has no Git remote, so no remote PR can be created.

## Final Integration Gate

Require all tests and validators on the final plugin commit, clean Git status, no Minipowers repository diff, successful personal marketplace reinstall, and installed-cache validation.
