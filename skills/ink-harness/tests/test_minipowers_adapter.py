import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from test_artifacts import design_text, plan_text
from test_config import valid_config


SKILL_ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = SKILL_ROOT / "scripts" / "build_minipowers_task_brief.py"
CONTRACT_PATH = SKILL_ROOT / "references" / "minipowers-adapter.md"
REVIEW_BUILDER_PATH = SKILL_ROOT / "scripts" / "build_review_package.py"
ROUTER_PATH = SKILL_ROOT / "scripts" / "route_phase.py"


def load_builder():
    if not MODULE_PATH.exists():
        return None
    spec = importlib.util.spec_from_file_location("ink_harness_minipowers_adapter", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def load_script(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class MinipowersTaskBriefTests(unittest.TestCase):
    def setUp(self):
        self.module = load_builder()
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)
        (self.root / "docs/product").mkdir(parents=True)
        (self.root / "docs/system/adr").mkdir(parents=True)
        (self.root / "docs/changes/sample-change").mkdir(parents=True)
        (self.root / "docs/product/PRODUCT.md").write_text("# Product\n", encoding="utf-8")
        (self.root / "docs/system/SYSTEM.md").write_text("# System\n", encoding="utf-8")
        config_path = self.root / ".spec-harness/project.yaml"
        config_path.parent.mkdir(parents=True)
        config_path.write_text(yaml.safe_dump(valid_config()), encoding="utf-8")
        self.design = self.root / "docs/changes/sample-change/implement-design.md"
        self.plan = self.root / "docs/changes/sample-change/implement-plan.md"
        self.design.write_text(design_text(revision=2), encoding="utf-8")
        self.plan.write_text(plan_text(design_revision=2, revision=3), encoding="utf-8")
        (self.root / "src").mkdir()
        (self.root / "src/sample.ts").write_text("export const sample = true;\n", encoding="utf-8")
        subprocess.run(["git", "init", "-b", "main", str(self.root)], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.root), "config", "user.email", "test@example.com"], check=True)
        subprocess.run(["git", "-C", str(self.root), "config", "user.name", "Test"], check=True)
        subprocess.run(["git", "-C", str(self.root), "add", "."], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-m", "freeze change"], check=True, capture_output=True)
        self._record_design_gate()

    def tearDown(self):
        self.tempdir.cleanup()

    def _record_design_gate(self):
        review_builder = load_script(REVIEW_BUILDER_PATH, "ink_harness_minipowers_review_builder")
        router = load_script(ROUTER_PATH, "ink_harness_minipowers_router")
        head = subprocess.run(
            ["git", "-C", str(self.root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        approval = self.root / "reviews/product-approval.yaml"
        approval.parent.mkdir(parents=True, exist_ok=True)
        approval.write_text(
            yaml.safe_dump(
                {
                    "decision": "approved",
                    "actor": "product-owner",
                    "role": "product-approver",
                    "approved_at": "2026-07-12T09:00:00Z",
                    "change_id": "sample-change",
                    "artifact_revisions": {"design": 2},
                    "risks": [],
                }
            ),
            encoding="utf-8",
        )
        package = review_builder.build_review_package(
            gate="design",
            current_commit=head,
            implementer=None,
            reviewer="spec-review-agent",
            evidence={},
            risks=[],
            approvals={"product": str(approval)},
            project_root=str(self.root),
            project_config=str(self.root / ".spec-harness/project.yaml"),
            blocking_findings=[],
            design_path=str(self.design),
            plan_path=None,
            artifact_revisions=None,
        )
        evidence = self.root / "reviews/design-gate.json"
        evidence.write_text(__import__("json").dumps(package) + "\n", encoding="utf-8")
        router.record_transition(
            self.root,
            "sample-change",
            {
                "current_state": "DESIGN_DRAFT",
                "target_state": "DESIGN_FROZEN",
                "task_type": "design",
            },
            actor="spec-review-agent",
            artifact_revision=2,
            evidence_paths=[str(evidence)],
        )

    def test_builds_project_local_brief_bound_to_batch_and_head(self):
        self.assertIsNotNone(self.module, "build_minipowers_task_brief.py must exist")
        output = self.module.build_task_brief(self.root, "sample-change", "B-01")
        expected = self.root / ".spec-harness/runs/sample-change/batches/B-01/task-brief.md"
        self.assertEqual(expected.resolve(), output)
        text = output.read_text(encoding="utf-8")
        head = subprocess.run(
            ["git", "-C", str(self.root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        for phrase in (
            f"source_commit: {head}",
            "change_id: sample-change",
            "batch_id: B-01",
            "design_revision: 2",
            "plan_revision: 3",
            "AC-01",
            "src/sample.ts",
            "Sample.run",
            "rtk test",
            "No semantic impact.",
            "Revert PR.",
            "Minipowers Method Contract",
            "Ink-Harness Control Boundary",
            "DESIGN_BLOCKED",
            "BATCH_BLOCKED",
        ):
            self.assertIn(phrase, text)
        self.assertRegex(text, r"design_sha256: [0-9a-f]{64}")
        self.assertRegex(text, r"plan_sha256: [0-9a-f]{64}")
        self.assertRegex(text, r"project_config_sha256: [0-9a-f]{64}")
        self.assertFalse((self.root / "docs/minipowers").exists())
        self.assertFalse((self.root / ".git/sdd").exists())

    def test_rejects_unknown_batch_without_writing(self):
        self.assertIsNotNone(self.module, "build_minipowers_task_brief.py must exist")
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "Batch B-99 is not declared"):
            self.module.build_task_brief(self.root, "sample-change", "B-99")
        self.assertFalse(
            (self.root / ".spec-harness/runs/sample-change/batches/B-99/task-brief.md").exists()
        )

    def test_rejects_missing_design_gate_ledger(self):
        self.assertIsNotNone(self.module, "build_minipowers_task_brief.py must exist")
        ledger = self.root / ".spec-harness/runs/sample-change/progress.md"
        ledger.unlink()
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "lifecycle is not ready for execution"):
            self.module.build_task_brief(self.root, "sample-change", "B-01")

    def test_rejects_dirty_plan_without_writing(self):
        self.assertIsNotNone(self.module, "build_minipowers_task_brief.py must exist")
        self.plan.write_text(self.plan.read_text(encoding="utf-8") + "\nDirty.\n", encoding="utf-8")
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "must match repository HEAD"):
            self.module.build_task_brief(self.root, "sample-change", "B-01")
        self.assertFalse(
            (self.root / ".spec-harness/runs/sample-change/batches/B-01/task-brief.md").exists()
        )

    def test_rejects_dirty_project_config_without_writing(self):
        self.assertIsNotNone(self.module, "build_minipowers_task_brief.py must exist")
        config_path = self.root / ".spec-harness/project.yaml"
        config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        config["project"]["name"] = "changed"
        config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "project config must match repository HEAD"):
            self.module.build_task_brief(self.root, "sample-change", "B-01")
        self.assertFalse(
            (self.root / ".spec-harness/runs/sample-change/batches/B-01/task-brief.md").exists()
        )

    def test_rejects_output_outside_batch_run_directory(self):
        self.assertIsNotNone(self.module, "build_minipowers_task_brief.py must exist")
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "output must stay inside Batch run directory"):
            self.module.build_task_brief(
                self.root,
                "sample-change",
                "B-01",
                output=self.root / "docs/overwrite.md",
            )
        self.assertFalse((self.root / "docs/overwrite.md").exists())

    def test_rejects_unsafe_change_id(self):
        self.assertIsNotNone(self.module, "build_minipowers_task_brief.py must exist")
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "change_id must be a safe slug"):
            self.module.build_task_brief(self.root, "../escape", "B-01")

    def test_rejects_unfrozen_design(self):
        self.assertIsNotNone(self.module, "build_minipowers_task_brief.py must exist")
        self.design.write_text(design_text(status="draft", revision=2, approved=False), encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", str(self.design.relative_to(self.root))], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-m", "draft design"], check=True, capture_output=True)
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "implementation requires frozen status"):
            self.module.build_task_brief(self.root, "sample-change", "B-01")


class MinipowersAdapterContractTests(unittest.TestCase):
    def test_contract_keeps_ink_as_only_controller(self):
        self.assertTrue(CONTRACT_PATH.is_file(), "minipowers-adapter.md must exist")
        text = CONTRACT_PATH.read_text(encoding="utf-8")
        for phrase in (
            "Ink-Harness is the only lifecycle controller",
            "docs/minipowers",
            ".git/sdd",
            "subagent-driven-development",
            "executing-plans",
            "using-git-worktrees",
            "finishing-a-development-branch",
            "one Minipowers Implementation Task",
            "one worktree",
            "one feature branch",
            "one pull request",
            "Batch Gate",
            "Integration Gate",
        ):
            self.assertIn(phrase, text)

if __name__ == "__main__":
    unittest.main()
