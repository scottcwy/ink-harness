import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]


class OpenCodeAdapterRoutingTests(unittest.TestCase):
    def test_execute_requires_explicit_named_batch_authorization(self):
        text = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        for phrase in (
            "never a default",
            "explicitly assigns a named Batch",
            "covers only the named Batch",
            "does not authorize OpenCode",
            "references/ink-harness-adapter.md",
        ):
            self.assertIn(phrase, text)

    def test_agent_contract_preserves_role_and_integration_separation(self):
        text = (SKILL_ROOT / "references/agent-contracts.md").read_text(encoding="utf-8")
        for phrase in (
            "must never select or activate it implicitly",
            "dedicated worktree and feature branch",
            "new repair commit",
            "independent Code Review Agent",
            "Integration Gate",
            "user-authorized main-branch integration",
        ):
            self.assertIn(phrase, text)


if __name__ == "__main__":
    unittest.main()
