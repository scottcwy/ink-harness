import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest import mock


SKILL_ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = SKILL_ROOT / "scripts" / "init_project.py"


def load_initializer():
    if not MODULE_PATH.exists():
        return None
    spec = importlib.util.spec_from_file_location("ink_harness_init_project", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def snapshot(root):
    result = {}
    for path in sorted(root.rglob("*")):
        relative = str(path.relative_to(root))
        result[relative] = None if path.is_dir() else path.read_bytes()
    return result


class ProjectInitializationTests(unittest.TestCase):
    def setUp(self):
        self.module = load_initializer()
        self.assertIsNotNone(self.module, "init_project.py must exist")
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)
        (self.root / ".git").mkdir()
        (self.root / "package.json").write_text(
            '{"name":"sample","scripts":{"test":"vitest run","lint":"eslint .","build":"tsc"}}',
            encoding="utf-8",
        )

    def tearDown(self):
        self.tempdir.cleanup()

    def test_detection_does_not_write_files(self):
        before = snapshot(self.root)
        result = self.module.detect_project(self.root)
        self.assertEqual(before, snapshot(self.root))
        self.assertEqual("sample", result["name"])

    def test_proposal_detects_package_manager_and_commands(self):
        (self.root / "pnpm-workspace.yaml").write_text("packages: []\n", encoding="utf-8")
        proposal = self.module.build_config_proposal(self.root)
        self.assertEqual("pnpm", proposal["project"]["package_manager"])
        self.assertEqual("rtk pnpm test", proposal["commands"]["test"])
        self.assertEqual("rtk pnpm lint", proposal["commands"]["lint"])

    def test_proposal_detects_forbidden_domain_from_project_instructions(self):
        (self.root / "AGENTS.md").write_text(
            "Never allow `api.example.com` in source or build artifacts.\n",
            encoding="utf-8",
        )
        proposal = self.module.build_config_proposal(self.root)
        self.assertEqual(
            ["api.example.com"],
            proposal["safety"]["forbidden_source_patterns"],
        )
        self.assertEqual(
            ["api.example.com"],
            proposal["safety"]["forbidden_build_patterns"],
        )

    def test_unconfirmed_init_refuses_to_write(self):
        before = snapshot(self.root)
        with self.assertRaises(self.module.ConfirmationRequired):
            self.module.initialize_project(self.root, confirmed=False)
        self.assertEqual(before, snapshot(self.root))

    def test_confirmed_init_creates_adapter_and_missing_document_roots(self):
        created = self.module.initialize_project(self.root, confirmed=True)
        self.assertTrue((self.root / ".spec-harness/project.yaml").is_file())
        self.assertTrue((self.root / "docs/product/PRODUCT.md").is_file())
        self.assertTrue((self.root / "docs/system/SYSTEM.md").is_file())
        self.assertTrue((self.root / "docs/system/adr").is_dir())
        self.assertTrue((self.root / "docs/changes").is_dir())
        self.assertIn(".spec-harness/project.yaml", created)

    def test_init_does_not_overwrite_existing_documents(self):
        product = self.root / "docs/product/PRODUCT.md"
        product.parent.mkdir(parents=True)
        product.write_text("# Existing Product\n", encoding="utf-8")
        self.module.initialize_project(self.root, confirmed=True)
        self.assertEqual("# Existing Product\n", product.read_text(encoding="utf-8"))

    def test_local_yaml_is_added_to_gitignore_once(self):
        gitignore = self.root / ".gitignore"
        gitignore.write_text("node_modules/\n", encoding="utf-8")
        self.module.initialize_project(self.root, confirmed=True)
        self.module.initialize_project(self.root, confirmed=True)
        lines = gitignore.read_text(encoding="utf-8").splitlines()
        self.assertEqual(1, lines.count(".spec-harness/local.yaml"))

    def test_init_rejects_file_where_directory_is_required(self):
        docs = self.root / "docs"
        docs.mkdir()
        (docs / "changes").write_text("conflict\n", encoding="utf-8")
        before = snapshot(self.root)
        with self.assertRaises(FileExistsError):
            self.module.initialize_project(self.root, confirmed=True)
        self.assertEqual(before, snapshot(self.root))

    def test_init_rejects_directory_at_product_document_path_atomically(self):
        product = self.root / "docs/product/PRODUCT.md"
        product.mkdir(parents=True)
        before = snapshot(self.root)
        with self.assertRaises(FileExistsError):
            self.module.initialize_project(self.root, confirmed=True)
        self.assertEqual(before, snapshot(self.root))

    def test_init_rejects_directory_at_system_document_path_atomically(self):
        system = self.root / "docs/system/SYSTEM.md"
        system.mkdir(parents=True)
        before = snapshot(self.root)
        with self.assertRaises(FileExistsError):
            self.module.initialize_project(self.root, confirmed=True)
        self.assertEqual(before, snapshot(self.root))

    def test_init_rejects_directory_at_project_config_path_atomically(self):
        config = self.root / ".spec-harness/project.yaml"
        config.mkdir(parents=True)
        before = snapshot(self.root)
        with self.assertRaises(FileExistsError):
            self.module.initialize_project(self.root, confirmed=True)
        self.assertEqual(before, snapshot(self.root))

    def test_init_rejects_invalid_existing_project_config_atomically(self):
        config = self.root / ".spec-harness/project.yaml"
        config.parent.mkdir(parents=True)
        config.write_text("version: 1\n", encoding="utf-8")
        before = snapshot(self.root)
        with self.assertRaisesRegex(ValueError, "invalid existing project adapter"):
            self.module.initialize_project(self.root, confirmed=True)
        self.assertEqual(before, snapshot(self.root))

    def test_existing_valid_adapter_repairs_missing_document_parents(self):
        config = self.root / ".spec-harness/project.yaml"
        config.parent.mkdir(parents=True)
        proposal = self.module.build_config_proposal(self.root)
        original = self.module.yaml.safe_dump(
            proposal,
            sort_keys=False,
            allow_unicode=True,
        )
        config.write_text(original, encoding="utf-8")

        self.module.initialize_project(self.root, confirmed=True)

        self.assertEqual(original, config.read_text(encoding="utf-8"))
        self.assertTrue((self.root / "docs/product/PRODUCT.md").is_file())
        self.assertTrue((self.root / "docs/system/SYSTEM.md").is_file())
        self.assertTrue((self.root / "docs/system/adr").is_dir())
        self.assertTrue((self.root / "docs/changes").is_dir())

    def test_mid_commit_failure_rolls_back_without_partial_files(self):
        gitignore = self.root / ".gitignore"
        gitignore.write_text("node_modules/", encoding="utf-8")
        before = snapshot(self.root)
        real_replace = Path.replace
        replacements = 0

        def fail_during_commit(source, target):
            nonlocal replacements
            replacements += 1
            if replacements == 2:
                raise OSError("simulated atomic replace failure")
            return real_replace(source, target)

        with mock.patch.object(Path, "replace", autospec=True, side_effect=fail_during_commit):
            with self.assertRaisesRegex(OSError, "simulated atomic replace failure"):
                self.module.initialize_project(self.root, confirmed=True)

        self.assertEqual(before, snapshot(self.root))


if __name__ == "__main__":
    unittest.main()
