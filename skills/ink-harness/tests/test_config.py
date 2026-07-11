import importlib.util
import tempfile
import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = SKILL_ROOT / "scripts" / "validate_config.py"


def load_validator():
    if not MODULE_PATH.exists():
        return None
    spec = importlib.util.spec_from_file_location("ink_harness_validate_config", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def valid_config():
    return {
        "version": 1,
        "project": {
            "name": "sample",
            "default_branch": "main",
            "package_manager": "pnpm",
        },
        "documents": {
            "product": "docs/product/PRODUCT.md",
            "system": "docs/system/SYSTEM.md",
            "adr_dir": "docs/system/adr",
            "changes_dir": "docs/changes",
        },
        "change_packet": {
            "design_file": "implement-design.md",
            "plan_file": "implement-plan.md",
        },
        "commands": {
            "install": "rtk pnpm install",
            "test": "rtk pnpm test",
            "typecheck": "rtk pnpm typecheck",
            "lint": "rtk pnpm lint",
            "build": "rtk pnpm build",
        },
        "pre_merge": {
            "timeout_minutes": 10,
            "required": ["affected_tests", "typecheck", "lint", "build", "safety_scan"],
        },
        "deep_audit": {
            "schedule": "weekly",
            "required_before_release": ["full_e2e", "dead_code", "duplication"],
        },
        "safety": {
            "forbidden_source_patterns": ["api.example.com"],
            "forbidden_build_patterns": ["api.example.com"],
            "build_output_dirs": ["dist"],
        },
        "batches": {
            "one_pr_per_batch": True,
            "independently_mergeable": True,
            "require_verification_matrix": True,
            "max_parallel": 3,
            "parallel_requirements": {
                "disjoint_files": True,
                "disjoint_public_interfaces": True,
                "no_unmerged_schema_dependency": True,
                "order_independent_behavior": True,
            },
        },
        "worktrees": {
            "enabled": True,
            "directory": ".worktrees",
            "branch_prefix": "codex/",
        },
        "review": {
            "design_gate": {"owner": "spec-review-agent"},
            "batch_gate": {"owner": "code-review-agent"},
            "integration_gate": {"owner": "tech-lead-agent"},
        },
        "merge": {
            "normal_batch": "auto",
            "require_human_approval": [
                "database_migration",
                "payment",
                "security",
                "production_config",
                "breaking_public_api",
                "irreversible_data_write",
            ],
        },
        "rollback": {
            "default": "revert_pr",
            "require_explicit_plan_for": [
                "database_migration",
                "external_protocol",
                "payment",
                "irreversible_data_write",
            ],
        },
    }


class ProjectConfigValidationTests(unittest.TestCase):
    def setUp(self):
        self.module = load_validator()
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)
        (self.root / "docs/product").mkdir(parents=True)
        (self.root / "docs/system/adr").mkdir(parents=True)
        (self.root / "docs/changes").mkdir(parents=True)

    def tearDown(self):
        self.tempdir.cleanup()

    def validate(self, config, base_config=None):
        self.assertIsNotNone(self.module, "validate_config.py must exist")
        return self.module.validate_project_config(config, self.root, base_config=base_config)

    def test_accepts_complete_project_config(self):
        self.assertEqual([], self.validate(valid_config()))

    def test_rejects_unknown_top_level_key(self):
        config = valid_config()
        config["unknown_key"] = True
        self.assertIn("unknown_key: unsupported field", self.validate(config))

    def test_rejects_missing_required_command(self):
        config = valid_config()
        del config["commands"]["test"]
        self.assertIn("commands.test: required", self.validate(config))

    def test_rejects_invalid_merge_policy(self):
        config = valid_config()
        config["merge"]["normal_batch"] = "sometimes"
        self.assertIn(
            "merge.normal_batch: expected auto or manual",
            self.validate(config),
        )

    def test_rejects_local_override_that_weakens_safety(self):
        base = valid_config()
        override = {"safety": {"forbidden_source_patterns": []}}
        self.assertIn(
            "safety.forbidden_source_patterns: local override cannot remove protected values",
            self.validate(override, base_config=base),
        )

    def test_accepts_partial_local_override(self):
        base = valid_config()
        override = {"worktrees": {"directory": ".local-worktrees"}}
        self.assertEqual([], self.validate(override, base_config=base))

    def test_rejects_secret_shaped_keys(self):
        config = valid_config()
        config["project"]["api_key"] = "not-a-real-key"
        self.assertIn(
            "project.api_key: secret-shaped keys are forbidden",
            self.validate(config),
        )

    def test_rejects_missing_document_parent(self):
        config = valid_config()
        config["documents"]["product"] = "missing/PRODUCT.md"
        self.assertIn(
            "documents.product: parent directory does not exist",
            self.validate(config),
        )


if __name__ == "__main__":
    unittest.main()
