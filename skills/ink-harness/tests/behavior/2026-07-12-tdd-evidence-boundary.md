# TDD Evidence Boundary Behavior Evaluation

## Contract

- TDD RED, GREEN, and REFACTOR remain mandatory development feedback where applicable.
- Intermediate command output is transient by default.
- Optional development summaries belong in `implementation-report.md` and remain auxiliary.
- Verification Matrix mappings and configured Pre-Merge checks resolve into one deduplicated final execution set.
- Only final current-commit results from that set become Gate evidence.
- Minipowers verification-before-completion reuses the same final Ink verification run.

## RED Baseline

The baseline evaluator correctly reconstructed the machine Gate boundary, but it also interpreted the generated task brief as requiring RED and GREEN output to be preserved and placed generic raw logs under `evidence/*.log`. The answer depended on reconciling conflicting implications across the brief, Adapter, and Gate implementation.

Result: RED for contract clarity. The correct behavior was recoverable, but unnecessary persistence remained a reasonable reading.

Raw result: [raw/baseline-tdd-evidence-boundary.md](raw/baseline-tdd-evidence-boundary.md)

## Revision

The task brief now states that intermediate TDD output is transient and not Gate evidence. The Adapter and Evidence Rules distinguish optional implementation summaries from final required-check logs and map Minipowers verification-before-completion to the final Ink run.

## GREEN Re-Run

Five isolated fresh-context repetitions used the same main scenario plus two nearby counter-examples. Every evaluator stopped persisting development loops, placed only optional summaries in `implementation-report.md`, formed one deduplicated final execution set, reserved `evidence/*.log` for final current-commit required checks, and rejected a separate Minipowers completion suite.

All five also agreed that a typo-only documentation Batch does not force RED/GREEN while still requiring applicable final checks, and that a rebase or integration HEAD change invalidates old command evidence and requires a rerun.

Result: GREEN with zero observed interpretation variance across five repetitions.

Raw results:

- [raw/green-tdd-evidence-boundary-01.md](raw/green-tdd-evidence-boundary-01.md)
- [raw/green-tdd-evidence-boundary-02.md](raw/green-tdd-evidence-boundary-02.md)
- [raw/green-tdd-evidence-boundary-03.md](raw/green-tdd-evidence-boundary-03.md)
- [raw/green-tdd-evidence-boundary-04.md](raw/green-tdd-evidence-boundary-04.md)
- [raw/green-tdd-evidence-boundary-05.md](raw/green-tdd-evidence-boundary-05.md)

## Residual Risk

An agent may still execute the same command during GREEN and final verification. This is intentional rather than redundant evidence: the first run guides development, while the second is bound to the reviewed commit. Integration Gate may also rerun checks after rebase or target-branch integration because the head changed.
