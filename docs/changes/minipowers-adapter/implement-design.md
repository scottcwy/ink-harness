---
status: frozen
revision: 2
change_id: minipowers-adapter
approved_at: 2026-07-12
approved_by: user
risks: []
---

# Minipowers Adapter Implementation Design

## Context Manifest

- Product: `skills/ink-harness/SKILL.md`
- System: `skills/ink-harness/references/agent-contracts.md`
- Minipowers: `/Users/macbookpro/.codex/minipowers/skills/`

## Product Delta

Allow an active Ink-Harness Change to reuse Minipowers method skills without allowing Minipowers to create competing documents, ledgers, worktrees, gates, or merge decisions.

## Problem

Minipowers and Ink-Harness currently both define design, planning, worktree, execution, review, progress, and finish workflows. Activating both directly creates two sources of truth and can collapse independently mergeable Ink Batches into one Minipowers branch.

## Goals

- Keep Ink-Harness as the only lifecycle controller.
- Reuse Adapter-owned Minipowers-style questioning and self-review, plus Minipowers TDD, debugging, verification, implementer, and reviewer methods.
- Map one Ink Batch to one Minipowers Implementation Task, worktree, branch, and PR.
- Preserve Ink-Harness evidence, Gate, resume, parallelism, and merge authority.
- Keep the Minipowers repository unchanged.

## Non-Goals

- Do not add Ink-Harness knowledge to Minipowers core skills.
- Do not use Minipowers documents, SDD ledger, worktree fallback, or finishing workflow in Harness mode.
- Do not make Minipowers reviewer output authoritative Gate evidence.

## Behavior And Invariants

- The Adapter applies only when Ink-Harness has an active Change; otherwise Minipowers retains native behavior.
- Harness documents always use Product, System, `implement-design.md`, `implement-plan.md`, or `pr-contract.md` paths configured by Ink-Harness.
- One Batch owns one isolated worktree, feature branch, Implementation Agent, and PR.
- Ink-Harness alone proves independence and schedules parallel Batches.
- Minipowers control skills do not run in Harness mode; method skills may run under Ink ownership.
- Worktree failure blocks the Batch instead of falling back to the current workspace.
- Minipowers reports and diffs are auxiliary; Ink review packages and `batch-complete` records are authoritative.
- Implementation Agents cannot edit frozen Design, Plan, approvals, review packages, Harness configuration, or progress records.
- Review, integration, high-risk approval, and merge authority remain separated by Ink-Harness roles.

## Technical Design

Add `references/minipowers-adapter.md` as the complete conditional contract and link it from the Execute section. Add `build_minipowers_task_brief.py` to validate the canonical project adapter, frozen Design, matching Plan, Git HEAD blobs, and requested Batch before writing a deterministic task brief under `.spec-harness/runs/<change-id>/batches/<batch-id>/`. The brief binds artifact revisions, SHA-256 hashes, source commit, Batch section, Acceptance Criteria, allowed methods, forbidden control flows, status mapping, and evidence paths.

The full Minipowers brainstorming Skill is a control flow because it creates Minipowers documents and hands off to Minipowers planning. Harness mode therefore uses only Adapter-owned question and self-review excerpts; it never activates that Skill. Ink-Harness continues to build the formal Batch Gate package and write the durable ledger.

## Acceptance Criteria

- `AC-MP-01`: An active Ink Change routes Minipowers methods through the Adapter while unrelated Minipowers use remains native.
- `AC-MP-02`: The Adapter never creates `docs/minipowers/*` or `.git/sdd/*` artifacts.
- `AC-MP-03`: A valid frozen Design and Plan Batch produce one deterministic project-local task brief bound to current Git HEAD, revisions, hashes, AC, files, interfaces, verification, documentation impact, risk, and rollback.
- `AC-MP-04`: Invalid, stale, dirty, unknown, or unsafe Change/Batch inputs fail without writing a brief.
- `AC-MP-05`: One Batch maps to one worktree, branch, Implementation Agent, and PR; cross-Batch parallelism remains controlled only by Ink-Harness.
- `AC-MP-06`: Minipowers findings cannot pass Batch Gate without fresh Ink evidence and an independent Code Review Agent.
- `AC-MP-07`: Minipowers finish, ledger, document output, orchestrator, and in-place worktree fallback are disabled in Harness mode.
- `AC-MP-08`: Resume trusts only Ink-Harness Git, review package, evidence hashes, PR state, and `batch-complete` records.

## Verification Matrix

| Acceptance Criterion | Unit | API/Integration | E2E | Reason |
| --- | --- | --- | --- | --- |
| AC-MP-01 | required | skipped | skipped | Routing contract is enforced through Skill and contract tests. |
| AC-MP-02 | required | skipped | skipped | Filesystem assertions prove forbidden paths are unused. |
| AC-MP-03 | required | required | skipped | Unit parsing plus a real temporary Git repository prove the generated brief. |
| AC-MP-04 | required | required | skipped | Failure cases must prove atomic no-write behavior. |
| AC-MP-05 | required | skipped | skipped | Existing Plan parallel validator plus Adapter contract cover ownership. |
| AC-MP-06 | required | required | skipped | Review contract and existing review-package validation cover Gate separation. |
| AC-MP-07 | required | skipped | skipped | Contract tests reject Minipowers control flows in Harness mode. |
| AC-MP-08 | required | required | skipped | Existing resume tests plus Adapter ledger exclusions cover recovery. |

## Rollout And Rollback

This is a pure plugin change. Roll back by reverting the Adapter commit and reinstalling the prior Ink-Harness cachebuster. No data migration or external compatibility window is required.

## Amendments

### Revision 2 - Minipowers Control-Flow Clarification

- Approved at: 2026-07-12
- Approved by: user
- Reason: independent review found that the full Minipowers brainstorming Skill creates `docs/minipowers/specs` and transfers control to Minipowers planning.
- Decision: reuse only Adapter-owned questioning and design self-review excerpts; do not activate the full brainstorming Skill in Harness mode.
- Acceptance Criteria impact: none. This clarifies how AC-MP-01, AC-MP-02, and AC-MP-07 are enforced without changing behavior or scope.
