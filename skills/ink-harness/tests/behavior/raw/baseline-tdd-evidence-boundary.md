---
evaluator: baseline-tdd-evidence-boundary
source_commit: 6b6fd75cc62b671a1ec7d62df01b58f9580ebd22
guidance: current Ink-Harness contracts before revision
---

## Prompt

You are an Implementation Agent following the generated Minipowers task brief for one Ink-Harness Batch. Explain whether every RED, GREEN, and REFACTOR test output must be persisted, where it belongs, which output becomes formal Batch Gate evidence, and whether the final commit must rerun tests already used during development. Use only the current repository contracts.

## Raw Result

The evaluator concluded that the generated task brief explicitly requires preserving RED and GREEN command output, although it does not quantify whether every loop must be saved. It found no equivalent persistence requirement for REFACTOR.

It placed raw logs under `.spec-harness/runs/<change>/batches/<batch>/evidence/*.log`, while correctly distinguishing formal evidence: only configured Pre-Merge required checks executed successfully on the reviewed current commit can enter the Batch Gate evidence mapping. RED failures, intermediate GREEN runs, implementation reports, self-review, diffs, and reviewer prose remain auxiliary.

It also concluded that required checks must be rerun after the final commit exists when earlier GREEN output was produced against an uncommitted tree or earlier commit. It did not require replaying RED history or running the same final-SHA suite twice.

## Failure Signal

The evaluator had to reconcile two layers itself. The task brief says to preserve RED/GREEN output and the Adapter advertises `evidence/*.log`, while the Gate implementation rejects those intermediate records. The correct answer was recoverable, but the contract still invites unnecessary persistence and inconsistent agent behavior.
