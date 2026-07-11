import importlib.util
import tempfile
import unittest
from pathlib import Path

import yaml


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
        config = {
            "documents": {"changes_dir": "docs/changes"},
            "change_packet": {
                "design_file": "implement-design.md",
                "plan_file": "implement-plan.md",
            },
        }
        path = self.root / ".spec-harness/project.yaml"
        path.parent.mkdir(parents=True)
        path.write_text(yaml.safe_dump(config), encoding="utf-8")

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
            "---\nstatus: frozen\nrevision: 1\nrisks: []\n---\n# Design\n",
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
            "---\nstatus: frozen\nrevision: 1\nrisks: []\n---\n# Design\n",
            encoding="utf-8",
        )
        (change / "implement-plan.md").write_text(
            "---\nstatus: in_progress\ndesign_revision: 1\n---\n# Plan\n",
            encoding="utf-8",
        )
        run = self.root / ".spec-harness/runs/sample-change"
        run.mkdir(parents=True)
        (run / "progress.md").write_text(
            "Batch B-01: complete (commit abc1234, review clean)\n",
            encoding="utf-8",
        )
        result = self.module.route_phase(self.root, "sample-change")
        self.assertEqual("resume", result["task_type"])
        self.assertEqual(["B-01"], result["completed_batches"])


if __name__ == "__main__":
    unittest.main()
