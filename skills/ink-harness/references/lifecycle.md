# Lifecycle Contract

## States

```text
UNINITIALIZED
  -> PROJECT_READY
  -> DESIGN_DRAFT
  -> DESIGN_FROZEN
  -> PLAN_READY
  -> BATCHES_RUNNING
  -> BATCHES_REVIEWED
  -> INTEGRATION_VERIFIED
  -> MERGED
```

Blocking and terminal states:

```text
DESIGN_BLOCKED
PLAN_BLOCKED
BATCH_BLOCKED
INTEGRATION_BLOCKED
SUPERSEDED
```

Advance one state only after the target state is materialized and its exit evidence exists. Record actor, timestamp, prior state, next state, artifact revision, current Git commit, and hashed evidence paths as `transition` JSON Lines in `.spec-harness/runs/<change>/progress.md`.

Only these forward transitions are valid:

```text
UNINITIALIZED -> PROJECT_READY
PROJECT_READY -> DESIGN_DRAFT
DESIGN_DRAFT -> DESIGN_FROZEN
DESIGN_FROZEN -> PLAN_READY
PLAN_READY -> BATCHES_RUNNING
BATCHES_RUNNING -> BATCHES_REVIEWED
BATCHES_REVIEWED -> INTEGRATION_VERIFIED
INTEGRATION_VERIFIED -> MERGED
```

Blocked states may return only to their documented recovery state. Design, Batch, and Integration transitions require the configured gate owner and a matching current-head review package. Reject unsafe change IDs, stale ledger state, missing evidence, revision mismatches, and newline-bearing ledger fields.

## Document States

Implementation Design:

```text
draft | frozen | superseded
```

Implementation Plan:

```text
planned | in_progress | blocked | verified | merged
```

Keep design status and delivery status separate. A design does not become `implemented`; a plan records delivery progress.

## Design Blocking And Amendments

When implementation reveals an invalid interface assumption, Acceptance Criterion, invariant, or codebase contradiction:

1. Stop the affected Batch.
2. Record `DESIGN_BLOCKED` and the evidence.
3. Let the Tech Lead classify the issue.
4. Change only the Plan when observable behavior and frozen constraints remain unchanged.
5. Create an Implementation Design amendment when behavior, invariants, or Acceptance Criteria change.
6. Increment the design revision and repeat the Design Gate.

Implementation Agents never amend frozen designs.

## Resume

On resume:

1. Read project configuration.
2. Read Design and Plan revisions.
3. Read Git branches, commits, and pull-request state when available.
4. Read the progress ledger.
5. Treat transition entries as valid only when their Gate package, actor, artifact revision, artifact hashes, policy, and evidence still match. A Design amendment invalidates the prior Design Gate.
6. Treat `batch-complete` entries as complete only when their commits are ancestors of current HEAD and their Batch Gate package and command evidence hashes still match.
7. Resume at the first incomplete or contradicted state.

Conversation summaries and agent memory are hints, not durable state.

Minipowers task reports, `.git/sdd/progress.md`, and finishing state are also hints, not durable Ink-Harness state. Resume only from the Ink ledger, validated Gate packages, evidence hashes, Git ancestry, and pull-request state.

## Rollback State

Pure code changes default to a revert pull request. Stateful changes must record compatibility windows, rollback steps, and recovery evidence before Integration Gate.
