import importlib.util
import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from test_artifacts import design_text, plan_text
from test_config import valid_config


SKILL_ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = SKILL_ROOT / "scripts" / "route_phase.py"
BUILDER_PATH = SKILL_ROOT / "scripts" / "build_review_package.py"
COMMON_PATH = SKILL_ROOT / "scripts" / "common.py"


def load_router():
    if not MODULE_PATH.exists():
        return None
    spec = importlib.util.spec_from_file_location("ink_harness_route_phase", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def load_builder():
    spec = importlib.util.spec_from_file_location("ink_harness_review_for_router", BUILDER_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class PhaseRouterTests(unittest.TestCase):
    def setUp(self):
        self.module = load_router()
        self.builder = load_builder()
        spec = importlib.util.spec_from_file_location("ink_harness_common_for_router", COMMON_PATH)
        self.common = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(self.common)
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
        subprocess.run(["git", "-C", str(self.root), "add", "."], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-m", "complete batch"], check=True, capture_output=True)
        return subprocess.run(
            ["git", "-C", str(self.root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def design_gate_evidence(self, commit, revision):
        change = self.root / "docs/changes/sample-change"
        approval = self.root / "reviews/product-approval.yaml"
        approval.parent.mkdir(parents=True, exist_ok=True)
        approval.write_text(
            yaml.safe_dump(
                {
                    "decision": "approved",
                    "actor": "product-owner",
                    "role": "product-approver",
                    "approved_at": "2026-07-11T12:05:00Z",
                    "change_id": "sample-change",
                    "artifact_revisions": {"design": revision},
                    "risks": [],
                }
            ),
            encoding="utf-8",
        )
        package = self.builder.build_review_package(
            gate="design",
            current_commit=commit,
            implementer=None,
            reviewer="spec-review-agent",
            evidence={},
            risks=[],
            approvals={"product": str(approval)},
            project_root=str(self.root),
            project_config=str(self.root / ".spec-harness/project.yaml"),
            blocking_findings=[],
            design_path=str(change / "implement-design.md"),
            plan_path=None,
            artifact_revisions=None,
        )
        evidence = self.root / "reviews/design-gate.json"
        evidence.write_text(json.dumps(package) + "\n", encoding="utf-8")
        return evidence

    def approve_existing_design(self, revision=1):
        commit = self.commit()
        evidence = self.design_gate_evidence(commit, revision)
        self.module.record_transition(
            self.root,
            "sample-change",
            {
                "current_state": "DESIGN_DRAFT",
                "target_state": "DESIGN_FROZEN",
                "task_type": "design",
            },
            actor="spec-review-agent",
            artifact_revision=revision,
            evidence_paths=[str(evidence)],
        )
        return commit

    def batch_gate_evidence(self, commit):
        config = yaml.safe_load(
            (self.root / ".spec-harness/project.yaml").read_text(encoding="utf-8")
        )
        evidence = {}
        evidence_root = self.root / "reviews/checks"
        evidence_root.mkdir(parents=True, exist_ok=True)
        for name in config["pre_merge"]["required"]:
            path = evidence_root / f"{name}.txt"
            path.write_text(f"{name} passed\n", encoding="utf-8")
            evidence[name] = {
                "path": str(path),
                "commit": commit,
                "timestamp": "2026-07-11T12:10:00Z",
                "command": f"rtk {name}",
                "scope": "B-01",
                "exit_status": 0,
            }
        change = self.root / "docs/changes/sample-change"
        package = self.builder.build_review_package(
            gate="batch",
            current_commit=commit,
            implementer="implementation-agent",
            reviewer="code-review-agent",
            evidence=evidence,
            risks=[],
            approvals={},
            project_root=str(self.root),
            project_config=str(self.root / ".spec-harness/project.yaml"),
            blocking_findings=[],
            design_path=str(change / "implement-design.md"),
            plan_path=str(change / "implement-plan.md"),
            artifact_revisions=None,
            batch_id="B-01",
        )
        package_path = self.root / "reviews/batch-package.json"
        package_path.write_text(json.dumps(package) + "\n", encoding="utf-8")
        return package_path

    def test_router_selects_init_for_unconfigured_project(self):
        self.assertIsNotNone(self.module, "route_phase.py must exist")
        result = self.module.route_phase(self.root, "sample-change")
        self.assertEqual("init", result["task_type"])
        self.assertEqual("UNINITIALIZED", result["current_state"])

    def test_router_requires_recorded_design_gate_for_frozen_design(self):
        self.assertIsNotNone(self.module, "route_phase.py must exist")
        self.configure()
        change = self.root / "docs/changes/sample-change"
        change.mkdir(parents=True)
        (change / "implement-design.md").write_text(
            design_text(revision=1),
            encoding="utf-8",
        )
        result = self.module.route_phase(self.root, "sample-change")
        self.assertEqual("review", result["task_type"])
        self.assertEqual("DESIGN_DRAFT", result["current_state"])
        self.assertEqual("DESIGN_FROZEN", result["target_state"])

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
        commit = self.approve_existing_design(revision=1)
        package = self.batch_gate_evidence(commit)
        with self.common.repository_state_lock(self.root):
            self.common.write_binding_registry(
                self.root,
                [
                    {
                        "change_id": "sample-change",
                        "batch_id": "B-01",
                        "worktree": str(self.root / ".worktrees/B-01"),
                        "branch": "codex/B-01",
                    }
                ],
            )
        self.module.record_batch_completion(
            self.root,
            "sample-change",
            "B-01",
            str(package),
        )
        result = self.module.route_phase(self.root, "sample-change")
        self.assertEqual("resume", result["task_type"])
        self.assertEqual(["B-01"], result["completed_batches"])
        with self.common.repository_state_lock(self.root):
            self.assertEqual([], self.common.load_binding_registry(self.root))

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
        self.approve_existing_design(revision=1)
        run = self.root / ".spec-harness/runs/sample-change"
        with (run / "progress.md").open("a", encoding="utf-8") as handle:
            handle.write("Batch B-01: complete (commit abc1234, review clean)\n")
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
        self.approve_existing_design(revision=1)
        run = self.root / ".spec-harness/runs/sample-change"
        with (run / "progress.md").open("a", encoding="utf-8") as handle:
            handle.write(
                "batch-complete "
                + json.dumps(
                    {
                        "batch_id": "B-01",
                        "commit": "deadbeef",
                        "review_package": {
                            "path": "reviews/missing.json",
                            "sha256": "0" * 64,
                        },
                    }
                )
                + "\n"
            )
        result = self.module.route_phase(self.root, "sample-change")
        self.assertEqual("execute", result["task_type"])
        self.assertEqual([], result.get("completed_batches", []))

    def test_unmerged_ledger_commit_does_not_resume(self):
        self.configure()
        change = self.root / "docs/changes/sample-change"
        change.mkdir(parents=True)
        (change / "implement-design.md").write_text(design_text(revision=1), encoding="utf-8")
        (change / "implement-plan.md").write_text(
            plan_text(design_revision=1).replace("status: planned", "status: in_progress"),
            encoding="utf-8",
        )
        self.approve_existing_design(revision=1)
        subprocess.run(
            ["git", "-C", str(self.root), "switch", "-c", "abandoned"],
            check=True,
            capture_output=True,
        )
        branch_file = self.root / "branch-only.txt"
        branch_file.write_text("unmerged\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", "branch-only.txt"], check=True)
        subprocess.run(
            ["git", "-C", str(self.root), "commit", "-m", "unmerged batch"],
            check=True,
            capture_output=True,
        )
        abandoned_commit = subprocess.run(
            ["git", "-C", str(self.root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        subprocess.run(
            ["git", "-C", str(self.root), "switch", "main"],
            check=True,
            capture_output=True,
        )
        run = self.root / ".spec-harness/runs/sample-change"
        with (run / "progress.md").open("a", encoding="utf-8") as handle:
            handle.write(
                "batch-complete "
                + json.dumps(
                    {
                        "batch_id": "B-01",
                        "commit": abandoned_commit,
                        "review_package": {
                            "path": "reviews/missing.json",
                            "sha256": "0" * 64,
                        },
                    }
                )
                + "\n"
            )
        result = self.module.route_phase(self.root, "sample-change")
        self.assertEqual("execute", result["task_type"])
        self.assertEqual([], result.get("completed_batches", []))

    def test_tampered_batch_review_evidence_does_not_resume(self):
        self.configure()
        change = self.root / "docs/changes/sample-change"
        change.mkdir(parents=True)
        (change / "implement-design.md").write_text(design_text(revision=1), encoding="utf-8")
        (change / "implement-plan.md").write_text(
            plan_text(design_revision=1).replace("status: planned", "status: in_progress"),
            encoding="utf-8",
        )
        commit = self.approve_existing_design(revision=1)
        package = self.batch_gate_evidence(commit)
        self.module.record_batch_completion(
            self.root,
            "sample-change",
            "B-01",
            str(package),
        )
        check = self.root / "reviews/checks/affected_tests.txt"
        check.write_text("tampered\n", encoding="utf-8")
        result = self.module.route_phase(self.root, "sample-change")
        self.assertEqual("execute", result["task_type"])
        self.assertEqual([], result.get("completed_batches", []))

    def test_legacy_unhashed_batch_line_does_not_resume(self):
        self.configure()
        change = self.root / "docs/changes/sample-change"
        change.mkdir(parents=True)
        (change / "implement-design.md").write_text(design_text(revision=1), encoding="utf-8")
        (change / "implement-plan.md").write_text(
            plan_text(design_revision=1).replace("status: planned", "status: in_progress"),
            encoding="utf-8",
        )
        commit = self.approve_existing_design(revision=1)
        ledger = self.root / ".spec-harness/runs/sample-change/progress.md"
        with ledger.open("a", encoding="utf-8") as handle:
            handle.write(f"Batch B-01: complete (commit {commit}, review clean)\n")
        result = self.module.route_phase(self.root, "sample-change")
        self.assertEqual("execute", result["task_type"])
        self.assertEqual([], result.get("completed_batches", []))

    def test_cli_records_batch_completion(self):
        self.configure()
        change = self.root / "docs/changes/sample-change"
        change.mkdir(parents=True)
        (change / "implement-design.md").write_text(design_text(revision=1), encoding="utf-8")
        (change / "implement-plan.md").write_text(
            plan_text(design_revision=1).replace("status: planned", "status: in_progress"),
            encoding="utf-8",
        )
        commit = self.approve_existing_design(revision=1)
        package = self.batch_gate_evidence(commit)
        process = subprocess.run(
            [
                "python3",
                str(MODULE_PATH),
                "--project-root",
                str(self.root),
                "--change-id",
                "sample-change",
                "--record-batch",
                "--batch-id",
                "B-01",
                "--review-package",
                str(package),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(0, process.returncode, process.stderr)
        ledger = self.root / ".spec-harness/runs/sample-change/progress.md"
        self.assertIn("batch-complete ", ledger.read_text(encoding="utf-8"))

    def test_batch_package_cannot_record_another_batch_id(self):
        self.configure()
        change = self.root / "docs/changes/sample-change"
        change.mkdir(parents=True)
        (change / "implement-design.md").write_text(design_text(revision=1), encoding="utf-8")
        (change / "implement-plan.md").write_text(
            plan_text(design_revision=1).replace("status: planned", "status: in_progress"),
            encoding="utf-8",
        )
        commit = self.approve_existing_design(revision=1)
        package = self.batch_gate_evidence(commit)
        with self.assertRaisesRegex(
            self.module.RoutePhaseError,
            "batch review package does not match current Batch",
        ):
            self.module.record_batch_completion(
                self.root,
                "sample-change",
                "B-99",
                str(package),
            )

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
        self.approve_existing_design(revision=1)
        result = self.module.route_phase(self.root, "sample-change")
        self.assertEqual("review", result["task_type"])
        self.assertEqual("BATCH_BLOCKED", result["current_state"])
        self.assertEqual(["tech-lead"], result["required_gates"])

    def test_record_transition_appends_durable_ledger(self):
        self.assertIsNotNone(self.module, "route_phase.py must exist")
        result, evidence = self.prepared_transition()
        commit = subprocess.run(
            ["git", "-C", str(self.root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        path = self.module.record_transition(
            self.root,
            "sample-change",
            result,
            actor="spec-review-agent",
            artifact_revision=2,
            evidence_paths=[str(evidence)],
        )
        text = path.read_text(encoding="utf-8")
        record = json.loads(text.removeprefix("transition "))
        self.assertEqual("DESIGN_DRAFT", record["current_state"])
        self.assertEqual("DESIGN_FROZEN", record["target_state"])
        self.assertEqual("spec-review-agent", record["actor"])
        self.assertEqual(2, record["artifact_revision"])
        self.assertEqual(commit, record["commit"])
        self.assertRegex(record["evidence"][0]["sha256"], r"^[0-9a-f]{64}$")

    def test_planned_route_advances_only_to_batches_running(self):
        self.configure()
        change = self.root / "docs/changes/sample-change"
        change.mkdir(parents=True)
        (change / "implement-design.md").write_text(design_text(revision=1), encoding="utf-8")
        (change / "implement-plan.md").write_text(
            plan_text(design_revision=1),
            encoding="utf-8",
        )
        self.approve_existing_design(revision=1)
        result = self.module.route_phase(self.root, "sample-change")
        self.assertEqual("PLAN_READY", result["current_state"])
        self.assertEqual("BATCHES_RUNNING", result["target_state"])

    def test_router_rejects_unsafe_change_id(self):
        with self.assertRaisesRegex(self.module.RoutePhaseError, "change_id must be a safe slug"):
            self.module.route_phase(self.root, "../escape")

    def prepared_transition(self):
        self.configure()
        change = self.root / "docs/changes/sample-change"
        change.mkdir(parents=True)
        (change / "implement-design.md").write_text(design_text(revision=2), encoding="utf-8")
        commit = self.commit()
        evidence = self.design_gate_evidence(commit, revision=2)
        result = {
            "current_state": "DESIGN_DRAFT",
            "target_state": "DESIGN_FROZEN",
            "task_type": "design",
        }
        return result, evidence

    def test_record_transition_rejects_illegal_jump(self):
        result, evidence = self.prepared_transition()
        result["target_state"] = "BATCHES_REVIEWED"
        with self.assertRaisesRegex(self.module.RoutePhaseError, "illegal state transition"):
            self.module.record_transition(
                self.root,
                "sample-change",
                result,
                actor="spec-review-agent",
                artifact_revision=2,
                evidence_paths=[str(evidence)],
            )

    def test_record_transition_rejects_wrong_gate_owner(self):
        result, evidence = self.prepared_transition()
        with self.assertRaisesRegex(
            self.module.RoutePhaseError,
            "DESIGN_FROZEN transition actor must be spec-review-agent",
        ):
            self.module.record_transition(
                self.root,
                "sample-change",
                result,
                actor="implementation-agent",
                artifact_revision=2,
                evidence_paths=[str(evidence)],
            )

    def test_record_transition_rejects_missing_evidence(self):
        result, _ = self.prepared_transition()
        with self.assertRaisesRegex(self.module.RoutePhaseError, "evidence is required"):
            self.module.record_transition(
                self.root,
                "sample-change",
                result,
                actor="spec-review-agent",
                artifact_revision=2,
                evidence_paths=[],
            )

    def test_record_transition_rejects_ledger_state_mismatch(self):
        result, evidence = self.prepared_transition()
        self.module.record_transition(
            self.root,
            "sample-change",
            result,
            actor="spec-review-agent",
            artifact_revision=2,
            evidence_paths=[str(evidence)],
        )
        stale = {
            "current_state": "PLAN_READY",
            "target_state": "BATCHES_RUNNING",
            "task_type": "execute",
        }
        with self.assertRaisesRegex(
            self.module.RoutePhaseError,
            "ledger current state is DESIGN_FROZEN, got PLAN_READY",
        ):
            self.module.record_transition(
                self.root,
                "sample-change",
                stale,
                actor="tech-lead-agent",
                artifact_revision=2,
                evidence_paths=[str(evidence)],
            )

    def test_record_transition_rejects_newline_in_actor(self):
        result, evidence = self.prepared_transition()
        with self.assertRaisesRegex(self.module.RoutePhaseError, "actor contains invalid characters"):
            self.module.record_transition(
                self.root,
                "sample-change",
                result,
                actor="spec-review-agent\nforged",
                artifact_revision=2,
                evidence_paths=[str(evidence)],
            )

    def test_record_transition_rejects_newline_in_evidence_path(self):
        result, evidence = self.prepared_transition()
        with self.assertRaisesRegex(
            self.module.RoutePhaseError,
            "evidence path contains invalid characters",
        ):
            self.module.record_transition(
                self.root,
                "sample-change",
                result,
                actor="spec-review-agent",
                artifact_revision=2,
                evidence_paths=[str(evidence) + "\nforged"],
            )

    def test_record_transition_rejects_unmaterialized_target_state(self):
        self.configure()
        commit = self.commit()
        evidence = self.root / "reviews/design.json"
        evidence.parent.mkdir(parents=True)
        evidence.write_text(
            json.dumps(
                {
                    "gate": "design",
                    "status": "ready_for_review",
                    "change_id": "sample-change",
                    "current_commit": commit,
                    "artifact_revisions": {"design": 2},
                }
            ),
            encoding="utf-8",
        )
        result = {
            "current_state": "DESIGN_DRAFT",
            "target_state": "DESIGN_FROZEN",
            "task_type": "design",
        }
        with self.assertRaisesRegex(
            self.module.RoutePhaseError,
            "target state DESIGN_FROZEN is not materialized",
        ):
            self.module.record_transition(
                self.root,
                "sample-change",
                result,
                actor="spec-review-agent",
                artifact_revision=2,
                evidence_paths=[str(evidence)],
            )

    def test_record_transition_rejects_stale_gate_evidence(self):
        result, evidence = self.prepared_transition()
        record = json.loads(evidence.read_text(encoding="utf-8"))
        record["current_commit"] = "deadbeef"
        evidence.write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaisesRegex(
            self.module.RoutePhaseError,
            "design gate evidence does not match current transition",
        ):
            self.module.record_transition(
                self.root,
                "sample-change",
                result,
                actor="spec-review-agent",
                artifact_revision=2,
                evidence_paths=[str(evidence)],
            )

    def test_record_transition_rejects_incomplete_gate_package(self):
        result, evidence = self.prepared_transition()
        record = json.loads(evidence.read_text(encoding="utf-8"))
        del record["artifact_hashes"]
        evidence.write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaisesRegex(
            self.module.RoutePhaseError,
            "design gate evidence does not match current transition",
        ):
            self.module.record_transition(
                self.root,
                "sample-change",
                result,
                actor="spec-review-agent",
                artifact_revision=2,
                evidence_paths=[str(evidence)],
            )

    def test_record_transition_rejects_wrong_artifact_hash(self):
        result, evidence = self.prepared_transition()
        record = json.loads(evidence.read_text(encoding="utf-8"))
        record["artifact_hashes"]["design"] = "0" * 64
        evidence.write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaisesRegex(
            self.module.RoutePhaseError,
            "design gate evidence does not match current transition",
        ):
            self.module.record_transition(
                self.root,
                "sample-change",
                result,
                actor="spec-review-agent",
                artifact_revision=2,
                evidence_paths=[str(evidence)],
            )

    def test_router_plans_after_recorded_design_gate(self):
        result, evidence = self.prepared_transition()
        self.module.record_transition(
            self.root,
            "sample-change",
            result,
            actor="spec-review-agent",
            artifact_revision=2,
            evidence_paths=[str(evidence)],
        )
        routed = self.module.route_phase(self.root, "sample-change")
        self.assertEqual("plan", routed["task_type"])
        self.assertEqual("DESIGN_FROZEN", routed["current_state"])

    def test_router_rejects_forged_design_transition_ledger(self):
        self.configure()
        change = self.root / "docs/changes/sample-change"
        change.mkdir(parents=True)
        design_path = change / "implement-design.md"
        design_path.write_text(design_text(revision=2), encoding="utf-8")
        commit = self.commit()
        evidence = self.root / "reviews/arbitrary.txt"
        evidence.parent.mkdir(parents=True)
        evidence.write_text("approved\n", encoding="utf-8")
        ledger = self.root / ".spec-harness/runs/sample-change/progress.md"
        ledger.parent.mkdir(parents=True)
        ledger.write_text(
            "transition "
            + json.dumps(
                {
                    "timestamp": "2026-07-11T12:00:00Z",
                    "current_state": "DESIGN_DRAFT",
                    "target_state": "DESIGN_FROZEN",
                    "task_type": "design",
                    "actor": "spec-review-agent",
                    "artifact_revision": 2,
                    "commit": commit,
                    "evidence": [
                        {
                            "path": str(evidence.relative_to(self.root)),
                            "sha256": hashlib.sha256(evidence.read_bytes()).hexdigest(),
                        }
                    ],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        routed = self.module.route_phase(self.root, "sample-change")
        self.assertEqual("review", routed["task_type"])
        self.assertEqual("DESIGN_DRAFT", routed["current_state"])

    def test_router_rejects_invalid_transition_chain_with_real_package(self):
        result, evidence = self.prepared_transition()
        package = json.loads(evidence.read_text(encoding="utf-8"))
        commit = subprocess.run(
            ["git", "-C", str(self.root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        ledger = self.root / ".spec-harness/runs/sample-change/progress.md"
        ledger.parent.mkdir(parents=True, exist_ok=True)
        ledger.write_text(
            "transition "
            + json.dumps(
                {
                    "timestamp": "2026-07-11T12:00:00Z",
                    "current_state": "UNINITIALIZED",
                    "target_state": result["target_state"],
                    "task_type": "design",
                    "actor": "spec-review-agent",
                    "artifact_revision": 2,
                    "artifact_hashes": package["artifact_hashes"],
                    "commit": commit,
                    "evidence": [
                        {
                            "path": str(evidence.relative_to(self.root)),
                            "sha256": hashlib.sha256(evidence.read_bytes()).hexdigest(),
                        }
                    ],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        routed = self.module.route_phase(self.root, "sample-change")
        self.assertEqual("review", routed["task_type"])

    def test_design_amendment_requires_new_design_gate(self):
        result, evidence = self.prepared_transition()
        self.module.record_transition(
            self.root,
            "sample-change",
            result,
            actor="spec-review-agent",
            artifact_revision=2,
            evidence_paths=[str(evidence)],
        )
        design_path = self.root / "docs/changes/sample-change/implement-design.md"
        design_path.write_text(
            design_path.read_text(encoding="utf-8").replace("revision: 2", "revision: 3", 1),
            encoding="utf-8",
        )
        subprocess.run(
            ["git", "-C", str(self.root), "add", str(design_path.relative_to(self.root))],
            check=True,
        )
        subprocess.run(
            ["git", "-C", str(self.root), "commit", "-m", "amend design"],
            check=True,
            capture_output=True,
        )
        routed = self.module.route_phase(self.root, "sample-change")
        self.assertEqual("review", routed["task_type"])
        self.assertEqual("DESIGN_DRAFT", routed["current_state"])

    def test_cli_records_explicit_completed_transition(self):
        result, evidence = self.prepared_transition()
        process = subprocess.run(
            [
                "python3",
                str(MODULE_PATH),
                "--project-root",
                str(self.root),
                "--change-id",
                "sample-change",
                "--record",
                "--from-state",
                result["current_state"],
                "--to-state",
                result["target_state"],
                "--task-type",
                result["task_type"],
                "--actor",
                "spec-review-agent",
                "--artifact-revision",
                "2",
                "--evidence",
                str(evidence),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(0, process.returncode, process.stderr)
        ledger = self.root / ".spec-harness/runs/sample-change/progress.md"
        self.assertTrue(ledger.is_file())


if __name__ == "__main__":
    unittest.main()
