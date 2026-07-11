import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from test_artifacts import design_text, plan_text
from test_config import valid_config


SKILL_ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = SKILL_ROOT / "scripts" / "route_phase.py"


def load_router():
    if not MODULE_PATH.exists():
        return None
    spec = importlib.util.spec_from_file_location("ink_harness_route_phase", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class PhaseRouterTests(unittest.TestCase):
    def setUp(self):
        self.module = load_router()
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)

    def tearDown(self):
        self.tempdir.cleanup()

    def configure(self):
        config = valid_config()
        (self.root / "docs/product").mkdir(parents=True)
        (self.root / "docs/system/adr").mkdir(parents=True)
        (self.root / "docs/changes").mkdir(parents=True)
        (self.root / "docs/product/PRODUCT.md").write_text("# Product\n", encoding="utf-8")
        (self.root / "docs/system/SYSTEM.md").write_text("# System\n", encoding="utf-8")
        path = self.root / ".spec-harness/project.yaml"
        path.parent.mkdir(parents=True)
        path.write_text(yaml.safe_dump(config), encoding="utf-8")

    def commit(self):
        subprocess.run(["git", "init", "-b", "main", str(self.root)], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.root), "config", "user.email", "test@example.com"], check=True)
        subprocess.run(["git", "-C", str(self.root), "config", "user.name", "Test"], check=True)
        marker = self.root / "marker.txt"
        marker.write_text("complete\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", "marker.txt"], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-m", "complete batch"], check=True, capture_output=True)
        return subprocess.run(
            ["git", "-C", str(self.root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def test_router_selects_init_for_unconfigured_project(self):
        self.assertIsNotNone(self.module, "route_phase.py must exist")
        result = self.module.route_phase(self.root, "sample-change")
        self.assertEqual("init", result["task_type"])
        self.assertEqual("UNINITIALIZED", result["current_state"])

    def test_router_selects_plan_for_frozen_design_without_plan(self):
        self.assertIsNotNone(self.module, "route_phase.py must exist")
        self.configure()
        change = self.root / "docs/changes/sample-change"
        change.mkdir(parents=True)
        (change / "implement-design.md").write_text(
            design_text(revision=1),
            encoding="utf-8",
        )
        result = self.module.route_phase(self.root, "sample-change")
        self.assertEqual("plan", result["task_type"])
        self.assertEqual("DESIGN_FROZEN", result["current_state"])

    def test_router_selects_resume_from_progress_ledger(self):
        self.assertIsNotNone(self.module, "route_phase.py must exist")
        self.configure()
        change = self.root / "docs/changes/sample-change"
        change.mkdir(parents=True)
        (change / "implement-design.md").write_text(
            design_text(revision=1),
            encoding="utf-8",
        )
        (change / "implement-plan.md").write_text(
            plan_text(design_revision=1).replace("status: planned", "status: in_progress"),
            encoding="utf-8",
        )
        commit = self.commit()
        run = self.root / ".spec-harness/runs/sample-change"
        run.mkdir(parents=True)
        (run / "progress.md").write_text(
            f"Batch B-01: complete (commit {commit}, review clean)\n",
            encoding="utf-8",
        )
        result = self.module.route_phase(self.root, "sample-change")
        self.assertEqual("resume", result["task_type"])
        self.assertEqual(["B-01"], result["completed_batches"])

    def test_merged_plan_ignores_old_progress_ledger(self):
        self.assertIsNotNone(self.module, "route_phase.py must exist")
        self.configure()
        change = self.root / "docs/changes/sample-change"
        change.mkdir(parents=True)
        (change / "implement-design.md").write_text(
            design_text(revision=1),
            encoding="utf-8",
        )
        (change / "implement-plan.md").write_text(
            plan_text(design_revision=1).replace("status: planned", "status: merged").replace(
                "execution: {}",
                "execution: {pr: pr-1, commit: abc1234, review: approved, ci: passed, merge_commit: def5678, merged_at: 2026-07-11T12:00:00Z}",
            ),
            encoding="utf-8",
        )
        run = self.root / ".spec-harness/runs/sample-change"
        run.mkdir(parents=True)
        (run / "progress.md").write_text(
            "Batch B-01: complete (commit abc1234, review clean)\n",
            encoding="utf-8",
        )
        result = self.module.route_phase(self.root, "sample-change")
        self.assertEqual("audit", result["task_type"])
        self.assertEqual("MERGED", result["current_state"])

    def test_invalid_ledger_commit_does_not_resume(self):
        self.assertIsNotNone(self.module, "route_phase.py must exist")
        self.configure()
        change = self.root / "docs/changes/sample-change"
        change.mkdir(parents=True)
        (change / "implement-design.md").write_text(design_text(revision=1), encoding="utf-8")
        (change / "implement-plan.md").write_text(
            plan_text(design_revision=1).replace("status: planned", "status: in_progress"),
            encoding="utf-8",
        )
        self.commit()
        run = self.root / ".spec-harness/runs/sample-change"
        run.mkdir(parents=True)
        (run / "progress.md").write_text(
            "Batch B-01: complete (commit deadbeef, review clean)\n",
            encoding="utf-8",
        )
        result = self.module.route_phase(self.root, "sample-change")
        self.assertEqual("execute", result["task_type"])
        self.assertEqual([], result.get("completed_batches", []))

    def test_blocked_plan_routes_to_blocked_review(self):
        self.assertIsNotNone(self.module, "route_phase.py must exist")
        self.configure()
        change = self.root / "docs/changes/sample-change"
        change.mkdir(parents=True)
        (change / "implement-design.md").write_text(design_text(revision=1), encoding="utf-8")
        blocked_plan = plan_text(design_revision=1).replace(
            "status: planned",
            "status: blocked\nblocked_state: BATCH_BLOCKED",
        )
        (change / "implement-plan.md").write_text(blocked_plan, encoding="utf-8")
        result = self.module.route_phase(self.root, "sample-change")
        self.assertEqual("review", result["task_type"])
        self.assertEqual("BATCH_BLOCKED", result["current_state"])
        self.assertEqual(["tech-lead"], result["required_gates"])

    def test_record_transition_appends_durable_ledger(self):
        self.assertIsNotNone(self.module, "route_phase.py must exist")
        result = {
            "current_state": "DESIGN_DRAFT",
            "target_state": "DESIGN_FROZEN",
            "task_type": "design",
        }
        path = self.module.record_transition(
            self.root,
            "sample-change",
            result,
            actor="spec-review-agent",
            artifact_revision=2,
            evidence_paths=["reviews/design.json"],
        )
        text = path.read_text(encoding="utf-8")
        self.assertIn("DESIGN_DRAFT -> DESIGN_FROZEN", text)
        self.assertIn("actor=spec-review-agent", text)
        self.assertIn("revision=2", text)


if __name__ == "__main__":
    unittest.main()
