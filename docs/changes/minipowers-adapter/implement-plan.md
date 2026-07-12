---
status: in_progress
change_id: minipowers-adapter
design_revision: 1
revision: 2
---

# Minipowers Adapter Implementation Plan

## Source

Implements frozen `implement-design.md` revision 1.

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
  - skills/ink-harness/scripts/build_minipowers_task_brief.py
  - skills/ink-harness/tests/test_minipowers_adapter.py
  - skills/ink-harness/tests/test_launcher.py
interfaces:
  - ink-harness minipowers-brief CLI
  - Minipowers Adapter contract
schema_changes: []
schema_dependencies: []
config_changes: []
config_dependencies: []
acceptance_criteria: [AC-MP-01, AC-MP-02, AC-MP-03, AC-MP-04, AC-MP-05, AC-MP-06, AC-MP-07, AC-MP-08]
order_independent: true
execution: {}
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

Add `ink-harness minipowers-brief --project-root <root> --change-id <id> --batch-id <id> [--output <path>]`. Output one Markdown brief under the Ink run directory by default.

### Verification

Write `test_minipowers_adapter.py` first and observe failures for the missing script and contract. Run the focused tests until green, then run all Ink-Harness tests, `compileall`, Skill validation, Plugin validation, and a temporary Git repository integration test. Do not run any miniapp build.

### Documentation Impact

Update Ink-Harness Skill and reference contracts. Do not create or modify Minipowers documents or source files.

### Risk And Rollback

Low-risk pure plugin change. Roll back with a revert commit and reinstall the previous cachebuster.

### Execution Record

Not started.

## Final Integration Gate

Require all tests and validators on the final plugin commit, clean Git status, no Minipowers repository diff, successful personal marketplace reinstall, and installed-cache validation.
