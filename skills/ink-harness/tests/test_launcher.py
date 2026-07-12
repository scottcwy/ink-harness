import subprocess
import unittest
from pathlib import Path


PLUGIN_ROOT = Path(__file__).resolve().parents[3]
LAUNCHER = PLUGIN_ROOT / "scripts" / "ink-harness"


class LauncherTests(unittest.TestCase):
    def test_help_lists_supported_commands(self):
        self.assertTrue(LAUNCHER.exists(), "root launcher must exist")
        result = subprocess.run(
            [str(LAUNCHER), "--help"],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(0, result.returncode)
        self.assertIn("validate-config", result.stdout)
        self.assertIn("review-package", result.stdout)
        self.assertIn("minipowers-brief", result.stdout)

    def test_subcommand_delegates_to_script_help(self):
        self.assertTrue(LAUNCHER.exists(), "root launcher must exist")
        result = subprocess.run(
            [str(LAUNCHER), "route", "--help"],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(0, result.returncode)
        self.assertIn("Route an Ink-Harness change", result.stdout)


if __name__ == "__main__":
    unittest.main()
