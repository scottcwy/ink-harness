import importlib.util
import tempfile
import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]


def load_module(name):
    path = SKILL_ROOT / "scripts" / f"{name}.py"
    if not path.exists():
        return None
    spec = importlib.util.spec_from_file_location(f"ink_harness_{name}", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def design_text(status="frozen", revision=2, approved=True):
    approval = "approved_at: 2026-07-11\napproved_by: human" if approved else "approved_at: null\napproved_by: null"
    return f"""---
status: {status}
revision: {revision}
change_id: sample-change
{approval}
risks: []
---
# Sample Change
## Context Manifest
- Product: `docs/product/PRODUCT.md`
## Product Delta
- `PRODUCT-01`
## Problem
Observed problem.
## Goals
Required outcome.
## Non-Goals
Excluded outcome.
## Behavior And Invariants
Preserved behavior.
## Technical Design
Implementation boundary.
## Acceptance Criteria
- `AC-01`: Observable result.
## Verification Matrix
| Acceptance Criterion | Unit | API/Integration | E2E | Reason |
| --- | --- | --- | --- | --- |
| AC-01 | required | skipped | skipped | Pure behavior. |
## Rollout And Rollback
Revert PR.
## Amendments
No amendments.
"""


def plan_text(design_revision=2, acceptance_id="AC-01"):
    return f"""---
status: planned
change_id: sample-change
design_revision: {design_revision}
---
# Sample Plan
## Source
Frozen design revision {design_revision}.
## Dependency Graph
B-01 has no dependencies.
## Batch B-01
### Goal
Deliver the result.
### Acceptance Criteria
- `{acceptance_id}`
### Files And Boundaries
- `src/sample.ts`
### Interfaces
- `Sample.run()`
### Verification
- `rtk test`
### Documentation Impact
No semantic impact.
### Risk And Rollback
Revert PR.
### Execution Record
Not started.
## Final Integration Gate
Run required checks.
"""


class ArtifactValidationTests(unittest.TestCase):
    def setUp(self):
        self.design_module = load_module("validate_design")
        self.plan_module = load_module("validate_plan")
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)

    def tearDown(self):
        self.tempdir.cleanup()

    def test_design_accepts_only_declared_states(self):
        self.assertIsNotNone(self.design_module, "validate_design.py must exist")
        path = self.root / "implement-design.md"
        path.write_text(design_text(status="implemented"), encoding="utf-8")
        self.assertIn(
            "status: expected draft, frozen, or superseded",
            self.design_module.validate_design(path),
        )

    def test_frozen_design_requires_revision_and_approval(self):
        self.assertIsNotNone(self.design_module, "validate_design.py must exist")
        path = self.root / "implement-design.md"
        path.write_text(design_text(revision=0, approved=False), encoding="utf-8")
        errors = self.design_module.validate_design(path)
        self.assertIn("revision: frozen design requires a positive revision", errors)
        self.assertIn("approval: frozen design requires approved_at and approved_by", errors)

    def test_plan_links_exact_design_revision(self):
        self.assertIsNotNone(self.plan_module, "validate_plan.py must exist")
        design = self.root / "implement-design.md"
        plan = self.root / "implement-plan.md"
        design.write_text(design_text(revision=2), encoding="utf-8")
        plan.write_text(plan_text(design_revision=1), encoding="utf-8")
        self.assertIn(
            "design_revision: expected 2, got 1",
            self.plan_module.validate_plan(plan, design),
        )

    def test_plan_rejects_missing_acceptance_mapping(self):
        self.assertIsNotNone(self.plan_module, "validate_plan.py must exist")
        design = self.root / "implement-design.md"
        plan = self.root / "implement-plan.md"
        design.write_text(design_text(), encoding="utf-8")
        plan.write_text(plan_text(acceptance_id="AC-99"), encoding="utf-8")
        self.assertIn(
            "Batch B-01: unknown acceptance criterion AC-99",
            self.plan_module.validate_plan(plan, design),
        )

    def assert_parallel_rejected(self, first, second, expected):
        self.assertIsNotNone(self.plan_module, "validate_plan.py must exist")
        safe, errors = self.plan_module.batches_are_parallel_safe([first, second])
        self.assertFalse(safe)
        self.assertIn(expected, errors)

    def test_parallel_batches_reject_same_file(self):
        self.assert_parallel_rejected(
            {"id": "B-01", "files": ["src/a.ts"]},
            {"id": "B-02", "files": ["src/a.ts"]},
            "B-01/B-02: shared files src/a.ts",
        )

    def test_parallel_batches_reject_same_public_interface(self):
        self.assert_parallel_rejected(
            {"id": "B-01", "interfaces": ["Chat.send"]},
            {"id": "B-02", "interfaces": ["Chat.send"]},
            "B-01/B-02: shared public interfaces Chat.send",
        )

    def test_parallel_batches_reject_unmerged_schema_dependency(self):
        self.assert_parallel_rejected(
            {"id": "B-01", "schema_changes": ["messages.client_id"]},
            {"id": "B-02", "schema_dependencies": ["messages.client_id"]},
            "B-01/B-02: unmerged schema dependency messages.client_id",
        )

    def test_parallel_batches_reject_order_dependent_behavior(self):
        self.assert_parallel_rejected(
            {"id": "B-01", "order_independent": False},
            {"id": "B-02", "order_independent": True},
            "B-01/B-02: merge order changes behavior",
        )


if __name__ == "__main__":
    unittest.main()
