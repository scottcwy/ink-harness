# Minipowers Adapter

Use this contract only when Ink-Harness has an active Change. Ink-Harness is the only lifecycle controller. Minipowers remains a general method library and must not create a competing control plane.

## Routing

The Adapter has priority when all are true:

- canonical `.spec-harness/project.yaml` exists
- Ink-Harness routes a named Change to the current phase
- the request belongs to that Change

Without an active Change, Minipowers keeps its native behavior.

## Document Ownership

Harness mode uses only Ink-Harness documents:

- Product and System documents from project configuration
- `implement-design.md` and `implement-plan.md` for a formal Change Packet
- `pr-contract.md` for an eligible lightweight change

Do not create `docs/minipowers/specs`, `docs/minipowers/plans`, or another formal design or plan. Minipowers brainstorming may shape the Design, Detailed planning may shape the Plan, and Compact planning may shape the PR Contract, but Ink paths, templates, revisions, status, and Gate rules remain authoritative.

## Allowed Minipowers Methods

Use these methods under Ink ownership:

- brainstorming questions and design self-review
- test-driven-development
- systematic-debugging
- verification-before-completion
- implementer prompt discipline and concise file handoffs
- task-reviewer spec-compliance and code-quality rubric

Do not activate these Minipowers control flows in Harness mode:

- `writing-plans` document output or execution handoff
- `subagent-driven-development` orchestrator
- `executing-plans`
- `using-git-worktrees`
- `finishing-a-development-branch`
- `.git/sdd` progress, briefs, reports, or review packages

## Execution Unit

One Ink Batch maps to one Minipowers Implementation Task, one worktree, one feature branch, one Implementation Agent, and one pull request. Ink-Harness creates the worktree and branch. A worktree failure produces `BATCH_BLOCKED`; never fall back to the current workspace.

Ink-Harness alone proves independence and schedules parallel Batches. Proven-independent Batches may execute concurrently in separate worktrees. Work inside one Batch, including fixes and review, remains serialized. Implementation Agents cannot dispatch another Implementation Agent.

Build the task brief with:

```bash
ink-harness minipowers-brief \
  --project-root <root> \
  --change-id <change-id> \
  --batch-id <B-NN>
```

The brief binds current Git HEAD, Design and Plan revisions and hashes, the exact Batch section, AC, files, interfaces, verification, documentation impact, risk, rollback, evidence path, and forbidden Harness artifacts.

## Evidence And Resume

Store auxiliary Minipowers material under:

```text
.spec-harness/runs/<change-id>/batches/<batch-id>/
```

Use:

- `task-brief.md`
- `implementation-report.md`
- `review.diff`
- `review-findings.md`
- `evidence/*.log`
- `batch-review-package.json`

Minipowers reports and diffs are navigation aids, not Gate evidence. Command evidence must still include the current commit, ISO timestamp, exit status, raw output path, and scope. Only the Ink-Harness Batch Gate package and hashed `batch-complete` record establish completion.

Resume ignores Minipowers memory and `.git/sdd`. Trust Ink-Harness Git ancestry, canonical artifacts, PR state, review packages, evidence hashes, and progress ledger.

## Status Mapping

- `DONE`: ready for independent Batch review, not complete
- `DONE_WITH_CONCERNS`: convert concerns into review findings
- `NEEDS_CONTEXT`: preserve the same Ink status and decision owner
- Design or AC contradiction: `DESIGN_BLOCKED`
- valid Design but impossible Batch: `BATCH_BLOCKED`
- failed integration or current-head verification: `INTEGRATION_BLOCKED`

Implementation Agents must not edit frozen Design, Plan, project configuration, approvals, review packages, or progress records. A Design contradiction stops work and returns to the Tech Lead for Plan correction or Design Amendment.

## Review And Integration

Implementation self-review never replaces independent review. A Code Review Agent may use the Minipowers task-reviewer rubric but must also check AC coverage, files and interfaces, Code Necessity, Verification Matrix, documentation impact, command evidence, safety checks, and implementer/reviewer separation.

Reviewer findings cannot directly produce `gate_passed`. Ink-Harness rebuilds the formal Batch Gate package. The Tech Lead then owns serialized integration, current-head CI, Integration Gate, high-risk human approval, and merge order. Minipowers finish and merge menus are disabled.
