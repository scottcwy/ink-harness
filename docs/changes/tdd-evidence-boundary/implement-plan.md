---
status: in_progress
change_id: tdd-evidence-boundary
design_revision: 2
revision: 2
---

# TDD Evidence Boundary Implementation Plan

## Source

Implements frozen `implement-design.md` revision 2.

## Dependency Graph

One independently mergeable Batch with no dependencies.

## Batch B-01

```yaml batch-metadata
id: B-01
parallel_group: null
depends_on: []
files:
  - .codex-plugin/plugin.json
  - docs/changes/tdd-evidence-boundary/implement-design.md
  - docs/changes/tdd-evidence-boundary/implement-plan.md
  - skills/ink-harness/references/minipowers-adapter.md
  - skills/ink-harness/references/evidence-rules.md
  - skills/ink-harness/scripts/build_minipowers_task_brief.py
  - skills/ink-harness/tests/test_minipowers_adapter.py
  - skills/ink-harness/tests/behavior/2026-07-12-tdd-evidence-boundary.md
  - skills/ink-harness/tests/behavior/raw/baseline-tdd-evidence-boundary.md
  - skills/ink-harness/tests/behavior/raw/green-tdd-evidence-boundary-01.md
  - skills/ink-harness/tests/behavior/raw/green-tdd-evidence-boundary-02.md
  - skills/ink-harness/tests/behavior/raw/green-tdd-evidence-boundary-03.md
  - skills/ink-harness/tests/behavior/raw/green-tdd-evidence-boundary-04.md
  - skills/ink-harness/tests/behavior/raw/green-tdd-evidence-boundary-05.md
interfaces:
  - Minipowers task brief method contract
  - Ink-Harness evidence contract
schema_changes: []
schema_dependencies: []
config_changes: []
config_dependencies: []
acceptance_criteria: [AC-TDD-EV-01, AC-TDD-EV-02, AC-TDD-EV-03, AC-TDD-EV-04, AC-TDD-EV-05]
order_independent: true
execution: {}
```

### Goal

Remove ambiguity between Minipowers TDD feedback and Ink-Harness final evidence without weakening either workflow.

### Acceptance Criteria

- `AC-TDD-EV-01`
- `AC-TDD-EV-02`
- `AC-TDD-EV-03`
- `AC-TDD-EV-04`
- `AC-TDD-EV-05`

### Files And Boundaries

Modify only the Adapter, Evidence Rules, task-brief generator, focused tests, Change Packet, behavior evidence, and plugin cachebuster listed in Batch metadata. Do not modify Minipowers core.

### Interfaces

Clarify existing natural-language contracts. Do not change CLI arguments, review package fields, lifecycle state, or required-check configuration.

### Verification

Establish a fresh-context RED baseline, add failing deterministic assertions, make the smallest wording changes, rerun focused and full tests, perform five fresh-context GREEN repetitions with nearby counter-examples, then run compileall, Design/Plan/Skill/Plugin validation, and diff-check. Do not run a miniapp build.

### Documentation Impact

Update the Adapter, Evidence Rules, and this Change Packet. Product and System documents are not affected.

### Risk And Rollback

Low-risk workflow wording change. Roll back with a revert commit and reinstall the previous cachebuster.

### Execution Record

Implementation and independent Batch review completed on `codex/tdd-evidence-boundary`. Remote PR and final current-commit evidence are recorded after the first implementation commit is pushed.

## Final Integration Gate

Require deterministic tests, fresh-context behavior evidence, independent Code Review, all validators, clean Minipowers repository, and a remote pull request from the Batch branch.
