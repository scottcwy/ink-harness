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


def design_text(status="frozen", revision=2, approved=True, second_criterion=False):
    approval = "approved_at: 2026-07-11\napproved_by: human" if approved else "approved_at: null\napproved_by: null"
    extra_criterion = "- `AC-02`: Second observable result.\n" if second_criterion else ""
    extra_matrix = "| AC-02 | required | skipped | skipped | Pure behavior. |\n" if second_criterion else ""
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
{extra_criterion}## Verification Matrix
| Acceptance Criterion | Unit | API/Integration | E2E | Reason |
| --- | --- | --- | --- | --- |
| AC-01 | required | skipped | skipped | Pure behavior. |
{extra_matrix}## Rollout And Rollback
Revert PR.
## Amendments
No amendments.
"""


def plan_text(design_revision=2, acceptance_id="AC-01", revision=1):
    return f"""---
status: planned
change_id: sample-change
design_revision: {design_revision}
revision: {revision}
---
# Sample Plan
## Source
Frozen design revision {design_revision}.
## Dependency Graph
B-01 has no dependencies.
## Batch B-01
```yaml batch-metadata
id: B-01
parallel_group: null
depends_on: []
files: [src/sample.ts]
interfaces: [Sample.run]
schema_changes: []
schema_dependencies: []
config_changes: []
config_dependencies: []
acceptance_criteria: [{acceptance_id}]
order_independent: true
execution: {{}}
```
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


def batch_text(batch_id, acceptance_id, parallel_group=None, depends_on=None):
    group = parallel_group or "null"
    dependencies = ", ".join(depends_on or [])
    return f"""## Batch {batch_id}
```yaml batch-metadata
id: {batch_id}
parallel_group: {group}
depends_on: [{dependencies}]
files: [src/{batch_id.lower()}.ts]
interfaces: [{batch_id}.run]
schema_changes: []
schema_dependencies: []
config_changes: []
config_dependencies: []
acceptance_criteria: [{acceptance_id}]
order_independent: true
execution: {{}}
```
### Goal
Deliver {batch_id}.
### Acceptance Criteria
- `{acceptance_id}`
### Files And Boundaries
- `src/{batch_id.lower()}.ts`
### Interfaces
- `{batch_id}.run`
### Verification
- `rtk test`
### Documentation Impact
No semantic impact.
### Risk And Rollback
Revert PR.
### Execution Record
Not started.
"""


def multi_batch_plan(*batches):
    return """---
status: planned
change_id: sample-change
design_revision: 2
---
# Sample Plan
## Source
Frozen design revision 2.
## Dependency Graph
Dependencies are declared in batch metadata.
""" + "\n".join(batches) + """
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

    def test_design_rejects_invalid_approval_actor(self):
        self.assertIsNotNone(self.design_module, "validate_design.py must exist")
        path = self.root / "implement-design.md"
        text = design_text().replace("approved_by: human", "approved_by: true")
        path.write_text(text, encoding="utf-8")
        self.assertIn(
            "approved_by: expected non-empty string",
            self.design_module.validate_design(path),
        )

    def test_design_resolves_context_manifest_sources(self):
        self.assertIsNotNone(self.design_module, "validate_design.py must exist")
        path = self.root / "docs/changes/sample/implement-design.md"
        path.parent.mkdir(parents=True)
        path.write_text(design_text(), encoding="utf-8")
        self.assertIn(
            "Context Manifest: missing docs/product/PRODUCT.md",
            self.design_module.validate_design(path, project_root=self.root),
        )

    def test_design_rejects_invalid_verification_decision(self):
        self.assertIsNotNone(self.design_module, "validate_design.py must exist")
        path = self.root / "implement-design.md"
        path.write_text(
            design_text().replace("| AC-01 | required | skipped | skipped |", "| AC-01 | maybe | skipped | skipped |"),
            encoding="utf-8",
        )
        self.assertIn(
            "Verification Matrix AC-01: Unit decision must be required, skipped, or not_applicable",
            self.design_module.validate_design(path),
        )

    def test_design_rejects_unresolved_example_tokens(self):
        self.assertIsNotNone(self.design_module, "validate_design.py must exist")
        path = self.root / "implement-design.md"
        path.write_text(design_text().replace("sample-change", "example-change"), encoding="utf-8")
        self.assertIn("artifact: unresolved example token", self.design_module.validate_design(path))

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

    def test_plan_links_exact_design_change_id(self):
        design = self.root / "implement-design.md"
        plan = self.root / "implement-plan.md"
        design.write_text(design_text(), encoding="utf-8")
        plan.write_text(
            plan_text().replace("change_id: sample-change", "change_id: other-change"),
            encoding="utf-8",
        )
        self.assertIn(
            "change_id: expected sample-change, got other-change",
            self.plan_module.validate_plan(plan, design),
        )

    def test_plan_requires_positive_revision(self):
        design = self.root / "implement-design.md"
        plan = self.root / "implement-plan.md"
        design.write_text(design_text(), encoding="utf-8")
        plan.write_text(plan_text().replace("revision: 1\n", "", 1), encoding="utf-8")
        self.assertIn(
            "revision: plan requires a positive revision",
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

    def test_plan_requires_complete_design_acceptance_coverage(self):
        self.assertIsNotNone(self.plan_module, "validate_plan.py must exist")
        design = self.root / "implement-design.md"
        plan = self.root / "implement-plan.md"
        design.write_text(design_text(second_criterion=True), encoding="utf-8")
        plan.write_text(plan_text(), encoding="utf-8")
        self.assertIn(
            "Acceptance Criteria: no Batch covers AC-02",
            self.plan_module.validate_plan(plan, design),
        )

    def test_real_plan_rejects_parallel_batches_with_shared_interface(self):
        self.assertIsNotNone(self.plan_module, "validate_plan.py must exist")
        design = self.root / "implement-design.md"
        plan = self.root / "implement-plan.md"
        design.write_text(design_text(), encoding="utf-8")
        second_batch = """
## Batch B-02
```yaml batch-metadata
id: B-02
parallel_group: G-01
depends_on: []
files: [src/other.ts]
interfaces: [Sample.run]
schema_changes: []
schema_dependencies: []
config_changes: []
config_dependencies: []
acceptance_criteria: [AC-01]
order_independent: true
execution: {}
```
### Goal
Second result.
### Acceptance Criteria
- `AC-01`
### Files And Boundaries
- `src/other.ts`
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
"""
        first = plan_text().replace("parallel_group: null", "parallel_group: G-01")
        plan.write_text(first.replace("## Final Integration Gate", second_batch + "\n## Final Integration Gate"), encoding="utf-8")
        self.assertIn(
            "B-01/B-02: shared public interfaces Sample.run",
            self.plan_module.validate_plan(plan, design),
        )

    def test_plan_rejects_direct_dependency_inside_parallel_group(self):
        design = self.root / "implement-design.md"
        plan = self.root / "implement-plan.md"
        design.write_text(design_text(second_criterion=True), encoding="utf-8")
        plan.write_text(
            multi_batch_plan(
                batch_text("B-01", "AC-01", parallel_group="G-01"),
                batch_text(
                    "B-02",
                    "AC-02",
                    parallel_group="G-01",
                    depends_on=["B-01"],
                ),
            ),
            encoding="utf-8",
        )
        self.assertIn(
            "B-01/B-02: logical dependency prevents parallel execution",
            self.plan_module.validate_plan(plan, design),
        )

    def test_plan_rejects_transitive_dependency_inside_parallel_group(self):
        design = self.root / "implement-design.md"
        plan = self.root / "implement-plan.md"
        design_body = design_text(second_criterion=True).replace(
            "## Verification Matrix",
            "- `AC-03`: Third observable result.\n## Verification Matrix",
        ).replace(
            "## Rollout And Rollback",
            "| AC-03 | required | skipped | skipped | Pure behavior. |\n## Rollout And Rollback",
        )
        design.write_text(design_body, encoding="utf-8")
        plan.write_text(
            multi_batch_plan(
                batch_text("B-01", "AC-01", parallel_group="G-01"),
                batch_text("B-02", "AC-02", depends_on=["B-01"]),
                batch_text(
                    "B-03",
                    "AC-03",
                    parallel_group="G-01",
                    depends_on=["B-02"],
                ),
            ),
            encoding="utf-8",
        )
        self.assertIn(
            "B-01/B-03: logical dependency prevents parallel execution",
            self.plan_module.validate_plan(plan, design),
        )

    def test_plan_rejects_dependency_cycle(self):
        design = self.root / "implement-design.md"
        plan = self.root / "implement-plan.md"
        design.write_text(design_text(second_criterion=True), encoding="utf-8")
        plan.write_text(
            multi_batch_plan(
                batch_text("B-01", "AC-01", depends_on=["B-02"]),
                batch_text("B-02", "AC-02", depends_on=["B-01"]),
            ),
            encoding="utf-8",
        )
        self.assertIn(
            "dependencies: cycle detected B-01 -> B-02 -> B-01",
            self.plan_module.validate_plan(plan, design),
        )

    def test_verified_plan_requires_execution_evidence(self):
        self.assertIsNotNone(self.plan_module, "validate_plan.py must exist")
        design = self.root / "implement-design.md"
        plan = self.root / "implement-plan.md"
        design.write_text(design_text(), encoding="utf-8")
        plan.write_text(plan_text().replace("status: planned", "status: verified"), encoding="utf-8")
        self.assertIn(
            "Batch B-01: verified plan requires PR, commit, review, and CI evidence",
            self.plan_module.validate_plan(plan, design),
        )

    def test_plan_rejects_duplicate_batch_ids(self):
        self.assertIsNotNone(self.plan_module, "validate_plan.py must exist")
        design = self.root / "implement-design.md"
        plan = self.root / "implement-plan.md"
        design.write_text(design_text(), encoding="utf-8")
        original = plan_text()
        batch_chunk = "## Batch B-01" + original.split("## Batch B-01", 1)[1].split(
            "## Final Integration Gate", 1
        )[0]
        duplicate = original.replace(
            "## Final Integration Gate",
            batch_chunk + "\n## Final Integration Gate",
        )
        plan.write_text(duplicate, encoding="utf-8")
        self.assertIn(
            "batches: duplicate Batch ID B-01",
            self.plan_module.validate_plan(plan, design),
        )

    def test_plan_rejects_malformed_list_items(self):
        design = self.root / "implement-design.md"
        plan = self.root / "implement-plan.md"
        design.write_text(design_text(), encoding="utf-8")
        plan.write_text(
            plan_text().replace("files: [src/sample.ts]", "files: [{path: src/sample.ts}]"),
            encoding="utf-8",
        )
        self.assertIn(
            "Batch B-01: files items must be non-empty strings",
            self.plan_module.validate_plan(plan, design),
        )

    def test_plan_rejects_malformed_parallel_group(self):
        design = self.root / "implement-design.md"
        plan = self.root / "implement-plan.md"
        design.write_text(design_text(), encoding="utf-8")
        plan.write_text(
            plan_text().replace("parallel_group: null", "parallel_group: [G-01]"),
            encoding="utf-8",
        )
        self.assertIn(
            "Batch B-01: parallel_group must be a non-empty string or null",
            self.plan_module.validate_plan(plan, design),
        )

    def test_plan_requires_explicit_file_ownership(self):
        design = self.root / "implement-design.md"
        plan = self.root / "implement-plan.md"
        design.write_text(design_text(), encoding="utf-8")
        plan.write_text(
            plan_text().replace("files: [src/sample.ts]", "files: []"),
            encoding="utf-8",
        )
        self.assertIn(
            "Batch B-01: files must contain at least one project-relative path",
            self.plan_module.validate_plan(plan, design),
        )

    def test_plan_rejects_file_path_outside_project(self):
        design = self.root / "implement-design.md"
        plan = self.root / "implement-plan.md"
        design.write_text(design_text(), encoding="utf-8")
        plan.write_text(
            plan_text().replace("files: [src/sample.ts]", "files: [../outside.ts]"),
            encoding="utf-8",
        )
        self.assertIn(
            "Batch B-01: files must be project-relative paths",
            self.plan_module.validate_plan(plan, design),
        )

    def test_merged_plan_requires_merge_evidence(self):
        self.assertIsNotNone(self.plan_module, "validate_plan.py must exist")
        design = self.root / "implement-design.md"
        plan = self.root / "implement-plan.md"
        design.write_text(design_text(), encoding="utf-8")
        merged = plan_text().replace("status: planned", "status: merged").replace(
            "execution: {}",
            "execution: {pr: pr-1, commit: abc1234, review: approved, ci: passed}",
        )
        plan.write_text(merged, encoding="utf-8")
        self.assertIn(
            "Batch B-01: merged plan requires merge_commit and merged_at evidence",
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

    def test_parallel_batches_reject_file_path_aliases(self):
        self.assert_parallel_rejected(
            {"id": "B-01", "files": ["src/a.ts"], "order_independent": True},
            {
                "id": "B-02",
                "files": ["src/../src/a.ts"],
                "order_independent": True,
            },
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

    def test_parallel_batches_require_order_independent_proof(self):
        self.assert_parallel_rejected(
            {"id": "B-01", "files": ["src/a.ts"]},
            {"id": "B-02", "files": ["src/b.ts"], "order_independent": True},
            "B-01/B-02: merge order changes behavior",
        )


if __name__ == "__main__":
    unittest.main()
