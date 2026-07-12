# Review Gate Contracts

## Design Gate

Owner: Spec Review Agent.

Required evidence:

- Context Manifest resolves to current Product, System, and ADR sources.
- Goals and non-goals are explicit.
- Behavior, invariants, edge cases, and failure paths are unambiguous.
- Acceptance Criteria are observable and use stable IDs.
- Verification Matrix covers each Acceptance Criterion.
- Risk and approval requirements are classified.
- Human product approval is recorded.

Exit: Design becomes `frozen` with positive revision, approval actor, and approval date.

The frozen file alone is not Gate evidence. Planning remains blocked until a `gate_passed` Design review package is rebuilt against current HEAD and the `DESIGN_DRAFT -> DESIGN_FROZEN` transition is recorded.

The Spec Review Agent does not review implementation code or approve code quality.

## Batch Gate

Owner: Code Review Agent.

Required evidence:

- Diff is limited to the Batch scope.
- Referenced Acceptance Criteria are satisfied.
- Required test and structural checks passed on the reviewed commit.
- Skipped test layers have explicit reasons.
- Documentation impact follows project policy.
- Code Necessity findings are resolved or explicitly deferred as non-blocking uncertainty.
- Implementer and reviewer identities differ.

Exit: Batch is eligible for serialized integration.

The Code Review Agent cannot redefine frozen behavior or modify the Design to match the implementation.

A Code Review Agent may use the Minipowers task-reviewer rubric, but its findings are inputs rather than Gate state. It must additionally verify Ink Acceptance Criteria, file and interface ownership, Code Necessity, Verification Matrix decisions, documentation impact, safety checks, command evidence, and role separation before Ink-Harness builds the formal Batch Gate package.

## Integration Gate

Owner: Tech Lead Agent.

Required evidence:

- Branch is current with the target branch.
- Required Pre-Merge checks passed on the current head.
- Cross-Batch interfaces remain consistent.
- Merge order remains valid.
- High-risk human approval exists when required.
- Rollback requirements are satisfied.
- No blocking Design or Batch finding remains.

Exit: ordinary Batch may auto-merge; high-risk Batch waits for human merge approval.

Build review packages from the canonical committed `.spec-harness/project.yaml`. It is the only authority for required checks, gate owners, and project-added high-risk categories. Alternate caller-selected adapters are invalid.

Review input must provide the configured Change Packet `implement-design.md` and, for Batch or Integration Gate, `implement-plan.md`. Configuration, Design, and Plan bytes must match the stated Git HEAD. The package reads current `change_id` and revisions from those files and hashes their contents. Caller-declared revisions are accepted only when they exactly match the files.

A completed package has `status: gate_passed`. Before a lifecycle transition trusts it, Ink-Harness rebuilds the package from its recorded paths and current repository state and requires exact equality, including required checks, owners, approvals, artifact hashes, evidence hashes, risks, and blocking findings.

Batch Gate packages include one `batch_id` that must exist in the committed Plan. The same package cannot mark another Batch complete. When the reviewed commit is an ancestor of current HEAD, snapshot validation reads configuration, Design, and Plan blobs from that commit and revalidates the complete package contract.

Risk categories come from the committed Design frontmatter. Review input must match that list exactly; an empty or reduced caller list cannot waive Design-declared risk or human approval.

Approval paths must point to YAML records with:

- `decision: approved`
- non-empty `actor`, `role`, and ISO-8601 `approved_at`
- the matching `change_id`
- `artifact_revisions` matching the reviewed Design and, when applicable, Plan
- `risks` listing every high-risk category covered by a human approval

Product approval uses role `product-approver`. High-risk merge approval uses role `human-approver`. Free-form approval notes are not approval evidence.

## Findings

Classify findings as blocking or non-blocking. A blocking finding prevents the gate from passing. Fixes must be reviewed again by the gate owner; a fix report is not approval.
