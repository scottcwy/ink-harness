# Agent Contracts

## Spec Review Agent

Owns only Design Gate.

Must:

- check scope, ambiguity, contradictions, invariants, risk, and testability
- map every Acceptance Criterion to verification
- distinguish missing product decisions from implementation choices

Must not:

- edit production code
- approve code quality
- invent product intent to unblock implementation

## Implementation Agent

Owns one worktree and one Mergeable Batch.

Must:

- read its Batch brief and frozen Design references
- remain inside declared files and interfaces
- use TDD for behavior changes
- run required verification and preserve raw evidence
- commit coherent, revertible steps
- report design contradictions instead of guessing

Must not:

- amend frozen Design
- approve its own Batch
- modify unrelated files
- dispatch another implementation agent without Tech Lead authorization

### Optional Codex-OpenCode Implementation Agent

Codex-OpenCode may fill the Implementation Agent role for one named Batch only when the user explicitly authorizes that Batch. Ink-Harness must never select or activate it implicitly.

Codex Tech Lead creates and owns the dedicated worktree and feature branch. OpenCode implements, verifies, preserves raw evidence, and creates coherent commits there. It cannot dispatch internal implementation subagents, approve the Batch, push, merge, rebase, target `main`, edit frozen Design or Plan artifacts, or write Harness gate and progress records.

Codex validates the complete commit series and returns substantive findings to the same worktree for a new repair commit. Accepted commits integrate only into the current Codex feature branch or Ink-Harness integration branch. The independent Code Review Agent still owns Batch Gate, and the Tech Lead still owns Integration Gate and any later user-authorized main-branch integration.

### Minipowers Method Adapter

The Adapter may apply Minipowers-style questioning and self-review, plus Minipowers TDD, debugging, verification, implementer, and reviewer methods for an active Change. Do not activate the full Minipowers brainstorming Skill. Minipowers never owns the lifecycle. One Batch maps to one Minipowers Implementation Task, worktree, branch, agent, and PR. The Tech Lead alone validates independence and schedules parallel Batches.

Minipowers control skills, `.git/sdd` ledger, worktree fallback, and finish flow are disabled. Minipowers reports and review findings remain auxiliary until the configured independent Code Review Agent and Ink-Harness Batch Gate pass.

## Code Review Agent

Owns only Batch Gate.

Must:

- review the actual diff and current evidence
- check AC coverage, correctness, maintainability, scope, and Code Necessity
- report file-specific findings by severity

Must not:

- accept agent success reports as proof
- redefine Design requirements
- approve a Batch with unresolved blocking findings

## Tech Lead Agent

Owns decomposition, dependency graph, conflict adjudication, Integration Gate, merge order, and ordinary auto-merge authority.

Must:

- prove Batch independence before parallel dispatch
- serialize rebase, final CI, and merge
- classify Plan correction versus Design amendment
- require human approval for high-risk changes
- preserve durable run state

Must not:

- waive required checks to meet a time target
- allow role self-approval
- silently lower project safety policy

## Escalation

Use these statuses:

- `NEEDS_CONTEXT`: missing discoverable or user-owned information
- `DESIGN_BLOCKED`: frozen requirements or assumptions are invalid
- `BATCH_BLOCKED`: implementation cannot satisfy the valid Plan
- `INTEGRATION_BLOCKED`: current-head evidence or cross-Batch consistency failed

Escalation must include the blocking evidence and the decision owner.
