---
name: ink-harness
description: "Use when Codex must initialize or operate a reusable spec-driven engineering workflow: clarify product intent, create or review an Implementation Design, create an Implementation Plan, split work into independently mergeable PR batches, coordinate worktrees or implementation agents, enforce Design/Batch/Integration review gates, audit evidence or unnecessary code, recover an interrupted change, or decide whether a small change can use a lightweight PR Contract."
---

# Ink-Harness

Turn product intent into controlled, evidence-backed changes. Treat the workflow as a state machine: classify first, load only the contracts for the active phase, enforce its entry and exit gates, and persist evidence before advancing.

## Phase 0: Classify Before Acting

Determine exactly one task type:

- `init`: create or repair `.spec-harness/project.yaml`
- `design`: clarify intent and create or amend `implement-design.md`
- `plan`: create or revise `implement-plan.md` from a frozen design
- `execute`: implement approved Mergeable Batches
- `review`: run the Design, Batch, or Integration Gate
- `audit`: run structural or deep quality checks
- `resume`: recover from repository and run state

Inspect the repository before asking questions. Locate `AGENTS.md`, project instructions, Git state, existing documents, tests, commands, and `.spec-harness/`. Never ask the user for facts that can be discovered locally.

When a project adapter exists, run:

```bash
python3 <skill-root>/scripts/route_phase.py \
  --project-root <absolute-project-root> \
  --change-id <change-id>
```

Treat the router result as the current lifecycle state. Do not skip directly to the user's requested later phase when an earlier required gate is incomplete.

## Classify The Change

Use a Change Packet when the change adds or alters any of:

- user-visible behavior or product scope
- public interfaces or external behavior
- data models or migrations
- architecture or module ownership
- configuration contracts
- critical business workflows
- error-handling contracts

Eligible small fixes, dependency updates, internal refactors, and documentation corrections may use the PR Contract template when none of those semantics change.

For substantial changes, implementation is forbidden until:

1. `implement-design.md` is `frozen` and approved.
2. `implement-plan.md` references the exact frozen design revision.
3. Each Batch maps to Acceptance Criteria and verification evidence.

## Load Phase Contracts

Read the referenced file completely when entering its phase:

- Design, amendment, state transition, and resume: [references/lifecycle.md](references/lifecycle.md)
- Design, Batch, or Integration review: [references/review-gates.md](references/review-gates.md)
- Agent dispatch, ownership, and escalation: [references/agent-contracts.md](references/agent-contracts.md)
- Verification Matrix, CI, or completion evidence: [references/evidence-rules.md](references/evidence-rules.md)
- Risk, approval, rollback, safety, or unnecessary-code decisions: [references/risk-policy.md](references/risk-policy.md)

Do not load every reference by default.

## Initialization

Run detection or proposal before writing:

```bash
python3 <skill-root>/scripts/init_project.py --project-root <root> --detect
python3 <skill-root>/scripts/init_project.py --project-root <root> --proposal
```

Require Tech Lead confirmation before:

```bash
python3 <skill-root>/scripts/init_project.py --project-root <root> --confirm
```

Initialization performs a complete path, template, and adapter preflight before writing. An existing `project.yaml` must validate; a conflicting file/directory path aborts with no repository changes. Initialization writes only missing files and rolls back partial writes on failure. It must not migrate or overwrite existing product or system documents without explicit authorization.

Validate the resulting adapter:

```bash
python3 <skill-root>/scripts/validate_config.py \
  <root>/.spec-harness/project.yaml \
  --project-root <root>
```

## Design

Use the product source for human intent and the system source for engineering constraints. Ask one unresolved decision at a time and provide a recommendation with its reason and disagreement risk.

The Implementation Design owns:

- Context Manifest
- product delta
- goals and non-goals
- behavior and invariants
- technical design
- stable Acceptance Criteria IDs
- Verification Matrix
- risk, rollout, rollback, and amendments

An Implementation Agent cannot edit a frozen design. A behavior, invariant, or Acceptance Criteria change requires an amendment and a new Design Gate.

Validate before freezing:

```bash
python3 <skill-root>/scripts/validate_design.py <implement-design.md> \
  --project-root <absolute-project-root>
```

## Plan

Create one Mergeable Batch per independently verifiable pull request. Commits inside the PR must be coherent and revertible, but need not be independently production-ready.

Each Batch declares exact project-relative files, interfaces, dependencies, Acceptance Criteria, verification, documentation impact, risk, rollback, and execution evidence. File paths are normalized before overlap checks, and Plan `change_id` must match its Design.

Each `## Batch B-NN` begins with a `yaml batch-metadata` block containing its ID, parallel group, dependencies, files, public interfaces, schema/config changes and dependencies, Acceptance Criteria, ordering declaration, and execution evidence. Markdown prose does not replace this machine-readable block.

Validate the plan against the frozen design:

```bash
python3 <skill-root>/scripts/validate_plan.py \
  <implement-plan.md> \
  --design <implement-design.md>
```

## Execute

Use one worktree, branch, and Implementation Agent per Mergeable Batch. The Implementation Agent cannot approve its own work.

Codex-OpenCode is an optional external Implementation Agent protocol, never a default. Use it only when the user explicitly assigns a named Batch to `Codex-OpenCode`, `codex-opencode`, `$codex-opencode`, or OpenCode delegation. That authorization covers only the named Batch and expires when it completes, fails, or is stopped. Load the installed `codex-opencode` Skill and its `references/ink-harness-adapter.md`; do not duplicate or weaken its worktree, commit, review, or integration contract. Merely entering `execute`, requesting multiple agents, or asking Ink-Harness to run Batches does not authorize OpenCode.

When Ink-Harness has an active Change, it may automatically use Minipowers method skills while retaining all control authority. Read [references/minipowers-adapter.md](references/minipowers-adapter.md) before using Minipowers in Design, Plan, Execute, Review, or Resume. Do not activate the full Minipowers `brainstorming` Skill or invoke Minipowers document output, orchestrator, worktree, ledger, or finishing flows in Harness mode. If Change ownership is ambiguous, route or clarify it before allowing native Minipowers behavior. Build one Batch-bound method brief with `build_minipowers_task_brief.py` before dispatching its Implementation Agent.

Parallel dispatch is allowed only when every concurrent pair has:

- no logical dependency
- no shared modified file
- no shared public interface
- no dependency on an unmerged schema or configuration change
- independent Acceptance Criteria and verification
- merge-order-independent behavior

Unproven independence means sequential execution. Implementation and Batch Review may run concurrently across proven-independent Batches; rebase, current-head CI, Integration Gate, and merge remain serialized by the Tech Lead.

## Review

Keep the gates separate:

- Spec Review Agent owns Design Gate.
- Code Review Agent owns Batch Gate.
- Tech Lead Agent owns Integration Gate, merge order, and final adjudication.

Build a deterministic package before claiming a gate is ready:

```bash
python3 <skill-root>/scripts/build_review_package.py \
  --input <review-input.json> \
  --output <review-package.json>
```

Reviewer reports do not replace fresh command evidence.

Treat repository and CI access controls as the authenticity boundary. Ink-Harness validates evidence integrity but does not claim cryptographic identity or command attestation; see [references/evidence-rules.md](references/evidence-rules.md).

The review input names the project root, validated project adapter, repository-local Design path, and Plan path for Batch or Integration Gate. The builder reads and hashes current artifact revisions. Required checks, gate owners, and high-risk categories are derived from the adapter; do not pass caller-invented substitutes. Approval evidence must follow [references/review-gates.md](references/review-gates.md).

After a Batch Gate package passes, persist resumable completion evidence:

```bash
python3 <skill-root>/scripts/route_phase.py \
  --project-root <root> \
  --change-id <change-id> \
  --record-batch \
  --batch-id <B-NN> \
  --review-package <batch-review-package.json>
```

## Resume

Trust Git, pull requests, artifact revisions, and `.spec-harness/runs/<change>/progress.md` over conversation memory. Never re-dispatch a Batch recorded complete unless repository evidence proves the ledger is wrong.

After an approved state transition, persist it:

```bash
python3 <skill-root>/scripts/route_phase.py \
  --project-root <root> \
  --change-id <change-id> \
  --record \
  --from-state <previous-state> \
  --to-state <materialized-state> \
  --task-type <phase> \
  --actor <gate-owner> \
  --artifact-revision <revision> \
  --evidence <evidence-path>
```

## Hard Rules

1. Do not implement a substantial change without a frozen Design and valid Plan.
2. Do not silently alter frozen behavior, invariants, or Acceptance Criteria.
3. Do not let an Implementation Agent approve its own work.
4. Do not run parallel Batches when independence is unproven.
5. Do not classify code as unnecessary because tests alone remain green.
6. Do not weaken safety rules through local configuration or run arguments.
7. Do not expose secrets in configuration, prompts, evidence, or reports.
8. Do not auto-merge high-risk changes without recorded human approval.
9. Do not claim completion without fresh verification on the current head.
10. Do not rewrite existing project documentation during initialization without explicit authorization.
