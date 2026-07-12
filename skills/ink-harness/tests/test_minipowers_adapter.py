import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from test_artifacts import design_text, plan_text
from test_config import valid_config


SKILL_ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = SKILL_ROOT / "scripts" / "build_minipowers_task_brief.py"
CONTRACT_PATH = SKILL_ROOT / "references" / "minipowers-adapter.md"
EVIDENCE_RULES_PATH = SKILL_ROOT / "references" / "evidence-rules.md"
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
        self.base = Path(self.tempdir.name)
        self.root = self.base / "repo"
        self.root.mkdir()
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
        self.worktree = self.base / "batch-worktree"
        subprocess.run(
            [
                "git",
                "-C",
                str(self.root),
                "worktree",
                "add",
                "-b",
                "codex/b-01",
                str(self.worktree),
                "HEAD",
            ],
            check=True,
            capture_output=True,
        )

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
        evidence.write_text(json.dumps(package) + "\n", encoding="utf-8")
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

    def build(self, change_id="sample-change", batch_id="B-01", implementation_agent="implementation-agent"):
        return self.module.build_task_brief(
            self.root,
            change_id,
            batch_id,
            worktree_path=self.worktree,
            implementation_agent=implementation_agent,
        )

    def test_builds_project_local_brief_bound_to_batch_and_head(self):
        self.assertIsNotNone(self.module, "build_minipowers_task_brief.py must exist")
        output = self.build()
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
            f"worktree: {self.worktree.resolve()}",
            "branch: codex/b-01",
            "implementation_agent: implementation-agent",
            "pr_required: true",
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

    def test_task_brief_separates_tdd_feedback_from_final_gate_evidence(self):
        output = self.build()
        text = output.read_text(encoding="utf-8")
        for phrase in (
            "Observe RED before implementation and GREEN afterward",
            "keep tests green through REFACTOR",
            "Intermediate RED, GREEN, and REFACTOR output is transient by default",
            "not Gate evidence",
            "same final Ink verification run",
            "Do not run a duplicate suite solely for Minipowers",
            "deduplicated final required-check execution set",
            "Run each unique command once",
            "final required-check raw output",
        ):
            self.assertIn(phrase, text)
        self.assertNotIn("preserve RED and GREEN command output", text)

    def test_rejects_unknown_batch_without_writing(self):
        self.assertIsNotNone(self.module, "build_minipowers_task_brief.py must exist")
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "Batch B-99 is not declared"):
            self.build(batch_id="B-99")
        self.assertFalse(
            (self.root / ".spec-harness/runs/sample-change/batches/B-99/task-brief.md").exists()
        )

    def test_rejects_missing_design_gate_ledger(self):
        self.assertIsNotNone(self.module, "build_minipowers_task_brief.py must exist")
        ledger = self.root / ".spec-harness/runs/sample-change/progress.md"
        ledger.unlink()
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "lifecycle is not ready for execution"):
            self.build()

    def test_rejects_dirty_plan_without_writing(self):
        self.assertIsNotNone(self.module, "build_minipowers_task_brief.py must exist")
        self.plan.write_text(self.plan.read_text(encoding="utf-8") + "\nDirty.\n", encoding="utf-8")
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "must match repository HEAD"):
            self.build()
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
            self.build()
        self.assertFalse(
            (self.root / ".spec-harness/runs/sample-change/batches/B-01/task-brief.md").exists()
        )

    def test_rejects_dirty_batch_owned_file(self):
        self.assertIsNotNone(self.module, "build_minipowers_task_brief.py must exist")
        target = self.root / "src/sample.ts"
        target.write_text("export const sample = false;\n", encoding="utf-8")
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "Batch-owned files must be clean"):
            self.build()

    def test_requires_registered_dedicated_worktree(self):
        self.assertIsNotNone(self.module, "build_minipowers_task_brief.py must exist")
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "registered dedicated worktree"):
            self.module.build_task_brief(
                self.root,
                "sample-change",
                "B-01",
                worktree_path=self.root,
                implementation_agent="implementation-agent",
            )

    def test_rejects_disabled_worktrees(self):
        config_path = self.root / ".spec-harness/project.yaml"
        config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        config["worktrees"]["enabled"] = False
        config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", str(config_path.relative_to(self.root))], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-m", "disable worktrees"], check=True, capture_output=True)
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "worktrees.enabled"):
            self.build()

    def test_rejects_branch_outside_configured_prefix(self):
        config_path = self.root / ".spec-harness/project.yaml"
        config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        config["worktrees"]["branch_prefix"] = "ink/"
        config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", str(config_path.relative_to(self.root))], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-m", "change branch prefix"], check=True, capture_output=True)
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "configured branch prefix"):
            self.build()

    def test_rejects_worktree_at_different_source_commit(self):
        target = self.worktree / "src/sample.ts"
        target.write_text("export const sample = 'new';\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.worktree), "add", "src/sample.ts"], check=True)
        subprocess.run(["git", "-C", str(self.worktree), "commit", "-m", "advance worktree"], check=True, capture_output=True)
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "source commit"):
            self.build()

    def test_rejects_dirty_worktree(self):
        target = self.worktree / "src/sample.ts"
        target.write_text("export const sample = false;\n", encoding="utf-8")
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "worktree must be clean"):
            self.build()

    def test_rejects_missing_implementation_agent(self):
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "implementation_agent is required"):
            self.module.build_task_brief(
                self.root,
                "sample-change",
                "B-01",
                worktree_path=self.worktree,
                implementation_agent="",
            )

    def test_rejects_unsafe_implementation_agent(self):
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "implementation_agent must be a safe ID"):
            self.module.build_task_brief(
                self.root,
                "sample-change",
                "B-01",
                worktree_path=self.worktree,
                implementation_agent="agent: injected",
            )

    def test_rebuild_is_idempotent_but_rebinding_same_batch_is_rejected(self):
        output = self.build()
        original = output.read_bytes()
        self.assertEqual(output, self.build())
        self.assertEqual(original, output.read_bytes())
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "cannot be rebound"):
            self.build(implementation_agent="other-agent")
        self.assertEqual(original, output.read_bytes())

    def test_failed_existing_brief_rebinding_does_not_leave_registry_claim(self):
        output = self.root / ".spec-harness/runs/sample-change/batches/B-01/task-brief.md"
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            "---\n"
            "batch_id: B-01\n"
            f"worktree: {self.worktree.resolve()}\n"
            "branch: codex/b-01\n"
            "implementation_agent: stale-agent\n"
            "---\n"
            "conflicting brief\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "cannot be rebound"):
            self.build()
        with self.module.repository_state_lock(self.root):
            bindings = self.module.load_binding_registry(self.root)
        self.assertEqual([], bindings)

    def test_mkdir_failure_does_not_leave_registry_claim(self):
        original_mkdir = Path.mkdir
        destination_parent = (
            self.root / ".spec-harness/runs/sample-change/batches/B-01"
        ).resolve()

        def fail_destination_mkdir(path, *args, **kwargs):
            if path.resolve() == destination_parent:
                raise OSError("disk failure")
            return original_mkdir(path, *args, **kwargs)

        with mock.patch.object(Path, "mkdir", autospec=True, side_effect=fail_destination_mkdir):
            with self.assertRaisesRegex(OSError, "disk failure"):
                self.build()
        with self.module.repository_state_lock(self.root):
            self.assertEqual([], self.module.load_binding_registry(self.root))

    def test_mkstemp_failure_does_not_leave_registry_claim(self):
        original_mkstemp = tempfile.mkstemp

        def fail_task_brief_mkstemp(*args, **kwargs):
            if kwargs.get("prefix") == ".task-brief-":
                raise OSError("disk failure")
            return original_mkstemp(*args, **kwargs)

        with mock.patch.object(
            self.module.tempfile,
            "mkstemp",
            side_effect=fail_task_brief_mkstemp,
        ):
            with self.assertRaisesRegex(OSError, "disk failure"):
                self.build()
        with self.module.repository_state_lock(self.root):
            self.assertEqual([], self.module.load_binding_registry(self.root))

    def test_rejects_worktree_or_branch_bound_to_another_active_batch(self):
        other = self.root / ".spec-harness/runs/sample-change/batches/B-02/task-brief.md"
        other.parent.mkdir(parents=True)
        other.write_text(
            "---\n"
            "batch_id: B-02\n"
            f"worktree: {self.worktree.resolve()}\n"
            "branch: codex/b-01\n"
            "implementation_agent: other-agent\n"
            "---\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "active Change sample-change Batch B-02"):
            self.build()

    def test_rejects_worktree_or_branch_bound_to_another_active_change(self):
        other = self.root / ".spec-harness/runs/other-change/batches/B-01/task-brief.md"
        other.parent.mkdir(parents=True)
        other.write_text(
            "---\n"
            "batch_id: B-01\n"
            f"worktree: {self.worktree.resolve()}\n"
            "branch: codex/b-01\n"
            "implementation_agent: other-agent\n"
            "---\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "active Change other-change Batch B-01"):
            self.build()

    def test_repo_wide_binding_rejects_reuse_from_another_linked_worktree(self):
        caller = self.base / "caller-worktree"
        subprocess.run(
            ["git", "-C", str(self.root), "worktree", "add", "--detach", str(caller), "HEAD"],
            check=True,
            capture_output=True,
        )
        binding = {
            "change_id": "sample-change",
            "batch_id": "B-01",
            "project_root": str(self.root),
            "worktree": str(self.worktree.resolve()),
            "branch": "codex/b-01",
            "implementation_agent": "implementation-agent",
            "source_commit": subprocess.run(
                ["git", "-C", str(self.root), "rev-parse", "HEAD"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip(),
            "brief_sha256": "a" * 64,
        }
        with self.module.repository_state_lock(self.root):
            self.module._claim_repo_binding(self.root, binding)
        conflicting = dict(
            binding,
            change_id="other-change",
            batch_id="B-02",
            project_root=str(caller),
            implementation_agent="other-agent",
            brief_sha256="b" * 64,
        )
        with self.module.repository_state_lock(caller):
            with self.assertRaisesRegex(
                self.module.MinipowersAdapterError,
                "active Change sample-change Batch B-01",
            ):
                self.module._claim_repo_binding(caller, conflicting)

    def test_repo_state_files_live_in_git_common_dir(self):
        with self.module.repository_state_lock(self.root):
            registry = self.module.binding_registry_path(self.root)
        self.assertTrue(registry.parent.parent.is_dir())
        self.assertFalse((self.root / ".spec-harness/runs/.state.lock").exists())
        self.assertFalse((self.root / ".spec-harness/runs/.bindings.json").exists())

    def test_rechecks_worktree_immediately_before_write(self):
        original = self.module._registered_worktree
        calls = 0

        def mutate_before_second_check(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                (self.worktree / "src/sample.ts").write_text(
                    "export const sample = false;\n", encoding="utf-8"
                )
            return original(*args, **kwargs)

        with mock.patch.object(
            self.module,
            "_registered_worktree",
            side_effect=mutate_before_second_check,
        ):
            with self.assertRaisesRegex(self.module.MinipowersAdapterError, "worktree must be clean"):
                self.build()
        self.assertEqual(2, calls)
        self.assertFalse(
            (self.root / ".spec-harness/runs/sample-change/batches/B-01/task-brief.md").exists()
        )

    def test_rejects_invalid_tracked_project_yaml_without_traceback(self):
        config_path = self.root / ".spec-harness/project.yaml"
        config_path.write_text("project: [unterminated\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", str(config_path.relative_to(self.root))], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-m", "break config"], check=True, capture_output=True)
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "invalid project YAML"):
            self.build()

    def test_rejects_incomplete_batch_dependency(self):
        self.assertIsNotNone(self.module, "build_minipowers_task_brief.py must exist")
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "dependency B-00 is not complete"):
            self.module._require_completed_dependencies(
                {"depends_on": ["B-00"]},
                {"completed_batches": []},
            )

    def test_preserves_multiline_acceptance_criterion(self):
        body = """## Acceptance Criteria
- `AC-01`: First line.
  Continuation line.
  - Nested condition.
- `AC-02`: Other criterion.
"""
        batch = "acceptance_criteria: [AC-01]"
        text = self.module._criterion_text(body, batch)
        self.assertIn("Continuation line.", text)
        self.assertIn("Nested condition.", text)
        self.assertNotIn("Other criterion.", text)

    def test_rejects_unsafe_change_id(self):
        self.assertIsNotNone(self.module, "build_minipowers_task_brief.py must exist")
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "change_id must be a safe slug"):
            self.build(change_id="../escape")

    def test_rejects_unfrozen_design(self):
        self.assertIsNotNone(self.module, "build_minipowers_task_brief.py must exist")
        self.design.write_text(design_text(status="draft", revision=2, approved=False), encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", str(self.design.relative_to(self.root))], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-m", "draft design"], check=True, capture_output=True)
        with self.assertRaisesRegex(self.module.MinipowersAdapterError, "implementation requires frozen status"):
            self.build()


class MinipowersAdapterContractTests(unittest.TestCase):
    def test_contract_keeps_ink_as_only_controller(self):
        self.assertTrue(CONTRACT_PATH.is_file(), "minipowers-adapter.md must exist")
        text = CONTRACT_PATH.read_text(encoding="utf-8")
        for phrase in (
            "Ink-Harness is the only lifecycle controller",
            "Do not activate the full Minipowers brainstorming Skill",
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

    def test_contracts_define_one_authoritative_final_verification_run(self):
        adapter = CONTRACT_PATH.read_text(encoding="utf-8")
        evidence = EVIDENCE_RULES_PATH.read_text(encoding="utf-8")
        shared_phrases = (
            "TDD is the development feedback loop",
            "Intermediate RED, GREEN, REFACTOR, and debugging output is transient by default",
            "Only final current-commit required checks are authoritative Gate evidence",
            "verification-before-completion uses that same final Ink verification run",
            "deduplicated final required-check execution set",
            "Each unique command runs once",
            "may satisfy multiple Acceptance Criteria or required-check mappings",
        )
        for text in (adapter, evidence):
            for phrase in shared_phrases:
                self.assertIn(phrase, text)

if __name__ == "__main__":
    unittest.main()
