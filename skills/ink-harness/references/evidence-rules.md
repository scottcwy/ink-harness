# Evidence Rules

## Verification Matrix

Choose layers by risk:

- Unit: pure functions, state transitions, isolated business behavior.
- API/Integration: public contracts, persistence, module boundaries, external adapters.
- E2E: critical user journeys and runtime behavior lower layers cannot prove.
- Structural: unused code, duplication, cycles, package boundaries, and configured safety scans.

Not every Batch adds every layer. An applicable skipped layer requires a written reason in the Plan and PR Contract.

## Development Feedback And Gate Evidence

TDD is the development feedback loop. It proves that a test can fail for the intended reason and guides implementation through RED, GREEN, and REFACTOR.

Intermediate RED, GREEN, REFACTOR, and debugging output is transient by default. Agents may summarize decisive commands in the implementation report when useful, but they do not need to persist every development iteration as a formal log.

Only final current-commit required checks are authoritative Gate evidence. The Verification Matrix is a coverage mapping, not a separate executable suite. Build one deduplicated final required-check execution set from the Verification Matrix mappings and configured Pre-Merge required checks.

Each unique command runs once on the final commit, and one result may satisfy multiple Acceptance Criteria or required-check mappings when its scope covers them. Do not rerun an unchanged final-commit command merely because it appears in both sources. Rerun when the evidence commit or integration head changes.

Minipowers verification-before-completion uses that same final Ink verification run. It does not create a second evidence suite. A command used during GREEN may run again after the final commit; the final run is authoritative because it is commit-bound.

## Fresh Evidence

Completion and merge claims require command output from the current commit. Agent reports, older CI, partial suites, and confidence statements are not evidence.

Each evidence record includes:

- command or check name
- commit
- timestamp
- exit status
- raw output path
- scope covered
- exit status equal to zero

The evidence path must exist inside the project when the review package is built. Evidence recorded for another commit, a missing or changed file, a nonzero exit status, or a caller-invented check list blocks the gate. Configuration and reviewed Change Packet artifacts must match the current HEAD blob.

## Trust Boundary

Ink-Harness verifies consistency, freshness, scope, Git ancestry, policy derivation, and file hashes. Repository permissions, branch protection, CI identity, and human account control are the trust anchors. A local plugin cannot cryptographically prove that an authorized repository writer actually ran a command or that an approval actor owns an external identity without a signing service or CI/provider attestation.

Do not invent a local shared secret or HMAC: project rules forbid secrets in harness state, and a secret available to the same writer would not establish independent identity. Projects needing adversarial authenticity must attach provider-signed CI attestations or review identities through an external integration. That integration is outside version 1; its absence is a documented residual risk, not permission to skip the required evidence contract.

Resumable Batch completion uses a `batch-complete` JSON Line that binds the Batch ID and reachable commit to a Batch Gate package path and SHA-256. Legacy free-form `review clean` text, missing packages, changed packages, or changed command evidence do not mark a Batch complete.

When the Minipowers Adapter is active, store its task brief, optional implementation summary, diff, findings, final required-check logs, and review package under `.spec-harness/runs/<change>/batches/<batch>/`. Minipowers prose, TDD history, self-review, `.git/sdd` files, and task-review verdicts are not fresh evidence and never mark a Batch complete.

## Pre-Merge Gate

Target: p95 under 10 minutes.

Possible required checks:

- affected tests
- typecheck
- lint
- API contract tests
- critical E2E
- build
- structural checks
- forbidden source and build scans

Meet the time target through affected-scope selection and parallel CI jobs, never by silently removing required coverage.

## Deep Quality Audit

Run on the project schedule and before release:

- full E2E
- mutation testing for high-risk modules
- repository-wide dead-code and duplication analysis
- long-running stability tests
- broad Code Necessity review

## Evidence Failure

If a required command fails, record the actual failure and block the gate. Do not replace it with a narrower passing command unless the Plan explicitly defines that narrower command as sufficient.
