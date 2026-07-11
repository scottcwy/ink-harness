# Risk, Safety, And Necessity Policy

## Human Approval

Require recorded human approval for:

- database migration
- payment behavior
- security or authentication policy
- production configuration
- breaking public API changes
- irreversible data writes

Projects may add categories. Local configuration and run arguments cannot remove the built-in minimum.

## Merge Authority

Ordinary Batches may auto-merge after Integration Gate. High-risk Batches remain blocked after automated approval until human approval is recorded.

## Rollback

Pure code changes default to a revert PR.

Require explicit compatibility window, rollback steps, and data recovery for:

- database migrations
- configuration protocols
- payment behavior
- external interface changes
- irreversible data writes

## Safety

Forbidden source and build patterns are blocking checks. Inspect configuration before builds that may emit a forbidden value, then scan permitted build output afterward.

Never place secrets in configuration, prompts, evidence, progress ledgers, fixtures, or review packages. Reject secret-shaped configuration keys.

In version 1, `.spec-harness/local.yaml` may override only `worktrees.directory`, the adapter's machine-specific path. Commands, document paths, review owners, gates, merge policy, risk policy, and safety policy remain committed project state; allowing local command overrides would make required checks bypassable.

## Code Necessity Gate

Do not infer unnecessary code from green tests alone.

Removal requires all applicable evidence:

1. No Product, System, Implementation Design, or PR Contract behavior requires it.
2. Static analysis finds no valid call path or supported external entry point.
3. Relevant tests and acceptance evidence remain unchanged after deletion.
4. Duplicate implementations have an existing canonical replacement.

Uncertain evidence produces a review finding, not automatic deletion.
