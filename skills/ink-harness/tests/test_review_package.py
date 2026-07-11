import importlib.util
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from test_config import valid_config
from test_artifacts import design_text, plan_text


SKILL_ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = SKILL_ROOT / "scripts" / "build_review_package.py"


def load_builder():
    if not MODULE_PATH.exists():
        return None
    spec = importlib.util.spec_from_file_location("ink_harness_review_package", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class ReviewPackageTests(unittest.TestCase):
    def setUp(self):
        self.module = load_builder()
        self.assertIsNotNone(self.module, "build_review_package.py must exist")
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)
        (self.root / "docs/product").mkdir(parents=True)
        (self.root / "docs/system/adr").mkdir(parents=True)
        (self.root / "docs/changes").mkdir(parents=True)
        (self.root / "docs/product/PRODUCT.md").write_text("# Product\n", encoding="utf-8")
        (self.root / "docs/system/SYSTEM.md").write_text("# System\n", encoding="utf-8")
        self.change_root = self.root / "docs/changes/sample-change"
        self.change_root.mkdir()
        self.design_path = self.change_root / "implement-design.md"
        self.plan_path = self.change_root / "implement-plan.md"
        self.design_path.write_text(design_text(revision=2), encoding="utf-8")
        self.plan_path.write_text(plan_text(design_revision=2, revision=3), encoding="utf-8")
        self.config_path = self.root / ".spec-harness/project.yaml"
        self.config_path.parent.mkdir(parents=True)
        config = valid_config()
        config["pre_merge"]["required"] = ["tests", "safety_scan"]
        self.write_config(config)
        subprocess.run(["git", "init", "-b", "main", str(self.root)], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.root), "config", "user.email", "test@example.com"], check=True)
        subprocess.run(["git", "-C", str(self.root), "config", "user.name", "Test"], check=True)
        marker = self.root / "marker.txt"
        marker.write_text("review head\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", "."], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-m", "review head"], check=True, capture_output=True)
        self.current_commit = subprocess.run(
            ["git", "-C", str(self.root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def tearDown(self):
        self.tempdir.cleanup()

    def evidence(self, commit=None, exit_status=0):
        commit = commit or self.current_commit
        result = {}
        for name in ("tests", "safety_scan"):
            path = self.root / f"{name}.txt"
            path.write_text(f"{name} passed\n", encoding="utf-8")
            result[name] = {
                "path": str(path),
                "commit": commit,
                "timestamp": "2026-07-11T12:00:00Z",
                "command": f"rtk {name}",
                "scope": "current batch",
                "exit_status": exit_status,
            }
        return result

    def write_config(self, config):
        self.config_path.write_text(yaml.safe_dump(config), encoding="utf-8")

    def set_design_risks(self, risks):
        text = self.design_path.read_text(encoding="utf-8")
        text = re.sub(r"^risks:.*$", f"risks: {json.dumps(risks)}", text, flags=re.MULTILINE)
        self.design_path.write_text(text, encoding="utf-8")
        subprocess.run(
            ["git", "-C", str(self.root), "add", str(self.design_path.relative_to(self.root))],
            check=True,
        )
        subprocess.run(
            ["git", "-C", str(self.root), "commit", "-m", "classify design risk"],
            check=True,
            capture_output=True,
        )
        self.current_commit = subprocess.run(
            ["git", "-C", str(self.root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def build(self, **overrides):
        payload = {
            "gate": "batch",
            "current_commit": self.current_commit,
            "implementer": "agent-1",
            "reviewer": "code-review-agent",
            "evidence": self.evidence(),
            "risks": [],
            "approvals": {},
            "project_root": str(self.root),
            "project_config": str(self.config_path),
            "design_path": str(self.design_path),
            "plan_path": str(self.plan_path),
            "artifact_revisions": None,
            "blocking_findings": [],
            "batch_id": "B-01",
        }
        payload.update(overrides)
        if payload["gate"] != "batch" and "batch_id" not in overrides:
            payload["batch_id"] = None
        return self.module.build_review_package(**payload)

    def approval(
        self,
        name,
        *,
        role=None,
        change_id="sample-change",
        design_revision=2,
        plan_revision=3,
        risks=None,
    ):
        path = self.root / f"{name}-approval.yaml"
        record = {
            "decision": "approved",
            "actor": f"{name}-owner",
            "role": role or f"{name}-approver",
            "approved_at": "2026-07-11T12:05:00Z",
            "change_id": change_id,
            "artifact_revisions": {"design": design_revision},
            "risks": risks or [],
        }
        if plan_revision is not None:
            record["artifact_revisions"]["plan"] = plan_revision
        path.write_text(yaml.safe_dump(record), encoding="utf-8")
        return str(path)

    def test_design_package_requires_product_approval(self):
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "design gate requires product approval",
        ):
            self.build(
                gate="design",
                implementer=None,
                reviewer="spec-review-agent",
                evidence={},
                approvals={},
            )

    def test_batch_package_rejects_self_approval(self):
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "implementation agent cannot approve its own batch",
        ):
            self.build(
                implementer="agent-1",
                reviewer="agent-1",
            )

    def test_batch_package_rejects_unknown_batch_id(self):
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "batch_id B-99 is not declared in the Plan",
        ):
            self.build(batch_id="B-99")

    def test_integration_package_requires_fresh_head_evidence(self):
        stale = self.evidence(commit="old0000")
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            f"evidence tests was recorded for old0000, expected {re.escape(self.current_commit)}",
        ):
            self.build(
                gate="integration",
                reviewer="tech-lead-agent",
                evidence=stale,
            )

    def test_high_risk_package_requires_human_approval(self):
        self.set_design_risks(["payment"])
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "payment risk requires human approval",
        ):
            self.build(
                gate="integration",
                reviewer="tech-lead-agent",
                risks=["payment"],
            )

    def test_high_risk_design_uses_product_approval_without_merge_approval(self):
        self.set_design_risks(["payment"])
        package = self.build(
            gate="design",
            implementer=None,
            reviewer="spec-review-agent",
            evidence={},
            risks=["payment"],
            approvals={"product": self.approval("product")},
        )
        self.assertEqual("gate_passed", package["status"])

    def test_package_rejects_missing_forbidden_pattern_scan(self):
        incomplete = self.evidence()
        del incomplete["safety_scan"]
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "safety_scan evidence is required",
        ):
            self.build(
                evidence=incomplete,
            )

    def test_rejects_failed_evidence(self):
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "evidence tests exit_status must be 0",
        ):
            self.build(evidence=self.evidence(exit_status=1))

    def test_rejects_nonexistent_evidence_path(self):
        invalid = self.evidence()
        invalid["tests"]["path"] = str(self.root / "missing.txt")
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "evidence tests path does not exist",
        ):
            self.build(evidence=invalid)

    def test_rejects_invalid_evidence_timestamp(self):
        invalid = self.evidence()
        invalid["tests"]["timestamp"] = "sometime"
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "evidence tests timestamp must be ISO-8601",
        ):
            self.build(evidence=invalid)

    def test_rejects_wrong_gate_owner(self):
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "batch gate reviewer must be code-review-agent",
        ):
            self.build(reviewer="another-reviewer")

    def test_rejects_blocking_findings(self):
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "blocking findings must be resolved",
        ):
            self.build(blocking_findings=["missing rollback"])

    def test_project_high_risk_category_requires_human_approval(self):
        config = valid_config()
        config["pre_merge"]["required"] = ["tests", "safety_scan"]
        config["merge"]["require_human_approval"].append("model_policy")
        self.write_config(config)
        subprocess.run(
            ["git", "-C", str(self.root), "add", ".spec-harness/project.yaml"],
            check=True,
        )
        subprocess.run(
            ["git", "-C", str(self.root), "commit", "-m", "add project risk"],
            check=True,
            capture_output=True,
        )
        self.current_commit = subprocess.run(
            ["git", "-C", str(self.root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        self.set_design_risks(["model_policy"])
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "model_policy risk requires human approval",
        ):
            self.build(
                gate="integration",
                reviewer="tech-lead-agent",
                risks=["model_policy"],
            )

    def test_rejects_secret_shaped_review_fields(self):
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "approvals.api_key: secret-shaped keys are forbidden",
        ):
            self.build(approvals={"api_key": "not-a-real-key"})

    def test_rejects_secret_like_review_values(self):
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "approvals.note: secret-like value is forbidden",
        ):
            self.build(approvals={"note": "Bearer abcdefghijk"})

    def test_rejects_commit_that_is_not_repository_head(self):
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "current_commit must equal repository HEAD",
        ):
            self.build(current_commit="abc1234", evidence=self.evidence(commit="abc1234"))

    def test_package_hashes_evidence_files(self):
        package = self.build()
        digest = package["evidence"]["tests"]["sha256"]
        self.assertRegex(digest, r"^[0-9a-f]{64}$")

    def test_rejects_noncanonical_project_config(self):
        alternate = self.root / "alternate-project.yaml"
        config = valid_config()
        config["pre_merge"]["required"] = ["tests", "safety_scan"]
        alternate.write_text(yaml.safe_dump(config), encoding="utf-8")
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "project_config must be .spec-harness/project.yaml",
        ):
            self.build(project_config=str(alternate))

    def test_rejects_dirty_plan_artifact(self):
        self.plan_path.write_text(
            self.plan_path.read_text(encoding="utf-8") + "\nUncommitted change.\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "plan artifact must match repository HEAD",
        ):
            self.build()

    def test_rejects_evidence_outside_project_root(self):
        outside = Path(self.tempdir.name).parent / "outside-ink-evidence.txt"
        outside.write_text("passed\n", encoding="utf-8")
        self.addCleanup(lambda: outside.unlink(missing_ok=True))
        evidence = self.evidence()
        evidence["tests"]["path"] = str(outside)
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "evidence tests path must be inside project root",
        ):
            self.build(evidence=evidence)

    def test_artifact_revisions_are_read_from_current_files(self):
        package = self.build()
        self.assertEqual({"design": 2, "plan": 3}, package["artifact_revisions"])

    def test_rejects_caller_declared_artifact_revision(self):
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "artifact_revisions must match current artifact files",
        ):
            self.build(artifact_revisions={"design": 999, "plan": 999})

    def test_rejects_non_string_evidence_command(self):
        invalid = self.evidence()
        invalid["tests"]["command"] = False
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "evidence tests command must be a non-empty string",
        ):
            self.build(evidence=invalid)

    def test_rejects_non_string_evidence_scope(self):
        invalid = self.evidence()
        invalid["tests"]["scope"] = 42
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "evidence tests scope must be a non-empty string",
        ):
            self.build(evidence=invalid)

    def test_rejects_unstructured_product_approval(self):
        path = self.root / "product-approval.txt"
        path.write_text("approved\n", encoding="utf-8")
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "product approval record",
        ):
            self.build(
                gate="design",
                implementer=None,
                reviewer="spec-review-agent",
                evidence={},
                approvals={"product": str(path)},
            )

    def test_rejects_product_approval_for_wrong_change(self):
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "product approval record change_id must be sample-change",
        ):
            self.build(
                gate="design",
                implementer=None,
                reviewer="spec-review-agent",
                evidence={},
                approvals={"product": self.approval("product", change_id="other-change")},
            )

    def test_rejects_human_approval_for_wrong_revision(self):
        self.set_design_risks(["payment"])
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "human approval record plan revision must be 3",
        ):
            self.build(
                gate="integration",
                reviewer="tech-lead-agent",
                risks=["payment"],
                approvals={
                    "human": self.approval(
                        "human",
                        role="human-approver",
                        plan_revision=2,
                        risks=["payment"],
                    )
                },
            )

    def test_rejects_human_approval_without_required_risk(self):
        self.set_design_risks(["payment"])
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "human approval record does not cover risk payment",
        ):
            self.build(
                gate="integration",
                reviewer="tech-lead-agent",
                risks=["payment"],
                approvals={
                    "human": self.approval(
                        "human",
                        role="human-approver",
                        risks=["security"],
                    )
                },
            )

    def test_rejects_caller_risks_that_omit_design_risk(self):
        self.set_design_risks(["payment"])
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "risks must match design artifact",
        ):
            self.build(risks=[])


if __name__ == "__main__":
    unittest.main()
