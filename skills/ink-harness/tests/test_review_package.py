import importlib.util
import unittest
from pathlib import Path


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


def evidence(commit="abc1234"):
    return {
        "tests": {"path": "evidence/tests.txt", "commit": commit},
        "safety_scan": {"path": "evidence/safety.txt", "commit": commit},
    }


class ReviewPackageTests(unittest.TestCase):
    def setUp(self):
        self.module = load_builder()
        self.assertIsNotNone(self.module, "build_review_package.py must exist")

    def test_design_package_requires_product_approval(self):
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "design gate requires product approval",
        ):
            self.module.build_review_package(
                gate="design",
                current_commit="abc1234",
                implementer=None,
                reviewer="spec-review-agent",
                evidence={},
                risks=[],
                approvals={},
            )

    def test_batch_package_rejects_self_approval(self):
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "implementation agent cannot approve its own batch",
        ):
            self.module.build_review_package(
                gate="batch",
                current_commit="abc1234",
                implementer="agent-1",
                reviewer="agent-1",
                evidence=evidence(),
                risks=[],
                approvals={},
            )

    def test_integration_package_requires_fresh_head_evidence(self):
        stale = evidence(commit="old0000")
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "evidence tests was recorded for old0000, expected abc1234",
        ):
            self.module.build_review_package(
                gate="integration",
                current_commit="abc1234",
                implementer="agent-1",
                reviewer="tech-lead-agent",
                evidence=stale,
                risks=[],
                approvals={},
            )

    def test_high_risk_package_requires_human_approval(self):
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "payment risk requires human approval",
        ):
            self.module.build_review_package(
                gate="integration",
                current_commit="abc1234",
                implementer="agent-1",
                reviewer="tech-lead-agent",
                evidence=evidence(),
                risks=["payment"],
                approvals={},
            )

    def test_package_rejects_missing_forbidden_pattern_scan(self):
        incomplete = evidence()
        del incomplete["safety_scan"]
        with self.assertRaisesRegex(
            self.module.ReviewPackageError,
            "safety_scan evidence is required",
        ):
            self.module.build_review_package(
                gate="batch",
                current_commit="abc1234",
                implementer="agent-1",
                reviewer="code-review-agent",
                evidence=incomplete,
                risks=[],
                approvals={},
            )


if __name__ == "__main__":
    unittest.main()
