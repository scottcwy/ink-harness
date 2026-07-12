---
status: frozen
revision: 2
change_id: tdd-evidence-boundary
approved_at: 2026-07-12
approved_by: user
risks: []
---

# TDD Evidence Boundary Implementation Design

## Context Manifest

- Workflow: `skills/ink-harness/SKILL.md`
- Adapter: `skills/ink-harness/references/minipowers-adapter.md`
- Evidence: `skills/ink-harness/references/evidence-rules.md`
- Generator: `skills/ink-harness/scripts/build_minipowers_task_brief.py`

## Product Delta

Make the Minipowers TDD loop and Ink-Harness verification evidence two explicit, non-competing layers. TDD remains the development feedback method; Ink evidence remains the authoritative proof for the final reviewed commit.

## Problem

The generated task brief currently tells an Implementation Agent to preserve RED and GREEN command output and separately tells it to store raw command output under the Batch run directory. Although the Batch Gate implementation accepts only configured current-commit checks, the wording can cause agents to persist every TDD iteration as formal evidence and run an unnecessary second completion suite.

## Goals

- Keep RED, GREEN, and REFACTOR as mandatory development feedback for behavior changes.
- Make intermediate TDD output transient by default and optional in the implementation report.
- Persist only final Verification Matrix and Pre-Merge checks as authoritative Gate evidence.
- Make Minipowers verification-before-completion use the Ink final verification run instead of creating a parallel duplicate run.
- Preserve current-commit binding, independent review, Batch Gate, and Integration Gate.

## Non-Goals

- Do not weaken or fork the Minipowers TDD method.
- Do not change the review package schema or required-check derivation.
- Do not let a development-loop GREEN result satisfy Batch Gate.
- Do not require every debugging or TDD command to become a durable artifact.

## Behavior And Invariants

- An Implementation Agent must observe a failing RED test before implementation and a passing GREEN test afterward when TDD applies.
- RED/GREEN/REFACTOR output is development feedback, not Gate evidence. It is not persisted by default.
- An implementation report may summarize the decisive RED and GREEN commands when useful for review, debugging, or handoff. Such summaries remain auxiliary.
- After the final Batch commit exists, run the Verification Matrix and configured Pre-Merge checks on that commit and persist their raw output as authoritative evidence.
- Treat the Verification Matrix as a coverage mapping. Resolve it with configured Pre-Merge checks into one deduplicated final execution set; execute each unique command once per evidence commit, allowing one result to satisfy multiple mappings when its scope covers them.
- Minipowers verification-before-completion refers to that same final Ink verification run. It must not trigger a second parallel suite solely to satisfy Minipowers.
- A final check may execute a command previously used during GREEN. That overlap is intentional because the final run is bound to the reviewed commit.
- Only final required-check records may enter the formal Batch Gate evidence mapping. Intermediate failures and development logs cannot pass or fail the Gate unless the final required check itself fails.

## Technical Design

Revise the task-brief method contract to distinguish TDD observation from durable evidence. Revise the Adapter and Evidence Rules to define auxiliary development records versus authoritative final evidence and a deduplicated final execution set. Add deterministic contract tests for the generated brief and reference text, plus fresh-context behavior evaluation showing that agents no longer persist every loop or run duplicate final suites.

No review package code or evidence schema changes are required because the current package already accepts exactly the configured required checks and binds them to the reviewed commit.

## Acceptance Criteria

- `AC-TDD-EV-01`: Generated Minipowers task briefs state that RED/GREEN/REFACTOR output is transient by default and cannot serve as Gate evidence.
- `AC-TDD-EV-02`: The Adapter and Evidence Rules state that only final current-commit Verification Matrix and Pre-Merge checks are persisted as authoritative evidence.
- `AC-TDD-EV-03`: Minipowers verification-before-completion is explicitly mapped to the same Ink final verification run and does not require a second suite.
- `AC-TDD-EV-04`: TDD discipline remains mandatory for applicable behavior changes, including observing RED before implementation and GREEN afterward.
- `AC-TDD-EV-05`: A fresh-context implementation response correctly separates optional development summaries from required final Gate evidence without weakening final current-commit verification.

## Verification Matrix

| Acceptance Criterion | Unit | API/Integration | E2E | Reason |
| --- | --- | --- | --- | --- |
| AC-TDD-EV-01 | required | skipped | skipped | Generated task-brief text is deterministic. |
| AC-TDD-EV-02 | required | skipped | skipped | Reference contracts are deterministic text. |
| AC-TDD-EV-03 | required | skipped | skipped | Method-to-Gate mapping is enforced by contract assertions. |
| AC-TDD-EV-04 | required | skipped | skipped | Contract assertions preserve mandatory TDD language. |
| AC-TDD-EV-05 | required | skipped | skipped | Fresh-context behavior evaluation checks interpretation. |

## Rollout And Rollback

This is a low-risk workflow wording change. Roll back by reverting the change commit and reinstalling the prior plugin cachebuster. No data migration or compatibility window is required.

## Amendments

### Revision 2 - Deduplicated Final Execution Set

- Approved at: 2026-07-12
- Approved by: user
- Reason: independent review found that treating the Verification Matrix and Pre-Merge checks as parallel executable suites still allowed duplicate final commands.
- Decision: the Verification Matrix remains a coverage mapping; it and configured Pre-Merge checks resolve into one deduplicated final execution set. Each unique command runs once per evidence commit and may satisfy multiple mappings when scope covers them.
- Acceptance Criteria impact: none. This clarifies AC-TDD-EV-02 and AC-TDD-EV-03 without changing scope.
