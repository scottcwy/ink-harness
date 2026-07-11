---
status: planned
change_id: example-change
design_revision: 1
revision: 1
---

# Example Change Implementation Plan

## Source

Implements frozen `implement-design.md` revision 1.

## Dependency Graph

Record Batch dependencies before execution.

## Batch B-01

```yaml batch-metadata
id: B-01
parallel_group: null
depends_on: []
files: []
interfaces: []
schema_changes: []
schema_dependencies: []
config_changes: []
config_dependencies: []
acceptance_criteria: [AC-EXAMPLE-01]
order_independent: true
execution: {}
```

### Goal

Replace this example with one independently mergeable outcome.

### Acceptance Criteria

- `AC-EXAMPLE-01`

### Files And Boundaries

Record exact files and ownership boundaries.

### Interfaces

Record consumed and produced interfaces.

### Verification

Record exact commands, expected results, and skipped-layer reasons.

### Documentation Impact

Record Product, System, ADR, Change, or no semantic documentation impact.

### Risk And Rollback

Record risk category, approval requirements, and rollback method.

### Execution Record

Record PR, CI, review, and merge evidence after execution.

## Final Integration Gate

Record the final current-head verification requirements.
