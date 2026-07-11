#!/usr/bin/env python3
import argparse
import json
import subprocess
import sys
from pathlib import Path

import yaml


SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
TEMPLATE_DIR = SKILL_ROOT / "assets" / "templates"


class ConfirmationRequired(RuntimeError):
    pass


def _read_package_json(root):
    path = root / "package.json"
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _default_branch(root):
    result = subprocess.run(
        ["git", "-C", str(root), "branch", "--show-current"],
        check=False,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip() or "main"


def detect_project(project_root):
    root = Path(project_root).resolve()
    package = _read_package_json(root)
    package_manager = "pnpm" if (root / "pnpm-workspace.yaml").exists() else "npm"
    if (root / "yarn.lock").exists():
        package_manager = "yarn"
    return {
        "name": package.get("name") or root.name,
        "default_branch": _default_branch(root),
        "package_manager": package_manager,
        "scripts": package.get("scripts") or {},
        "has_product": (root / "docs/product/PRODUCT.md").is_file(),
        "has_system": (root / "docs/system/SYSTEM.md").is_file(),
    }


def _command(package_manager, name):
    if package_manager == "pnpm":
        return f"rtk pnpm {name}"
    if package_manager == "yarn":
        return f"rtk yarn {name}"
    return f"rtk npm run {name}" if name != "install" else "rtk npm install"


def build_config_proposal(project_root):
    detected = detect_project(project_root)
    package_manager = detected["package_manager"]
    return {
        "version": 1,
        "project": {
            "name": detected["name"],
            "default_branch": detected["default_branch"],
            "package_manager": package_manager,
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
            "install": _command(package_manager, "install"),
            "test": _command(package_manager, "test"),
            "typecheck": _command(package_manager, "typecheck"),
            "lint": _command(package_manager, "lint"),
            "build": _command(package_manager, "build"),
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
            "forbidden_source_patterns": [],
            "forbidden_build_patterns": [],
            "build_output_dirs": [],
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


def _copy_if_missing(template_name, destination, created, root):
    if destination.exists():
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        (TEMPLATE_DIR / template_name).read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    created.append(str(destination.relative_to(root)))


def _ensure_gitignore(root):
    entry = ".spec-harness/local.yaml"
    path = root / ".gitignore"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    if entry not in lines:
        with path.open("a", encoding="utf-8") as handle:
            if lines and not path.read_text(encoding="utf-8").endswith("\n"):
                handle.write("\n")
            handle.write(f"{entry}\n")


def initialize_project(project_root, confirmed=False):
    root = Path(project_root).resolve()
    if not confirmed:
        raise ConfirmationRequired("Tech Lead confirmation is required before initialization")

    created = []
    (root / ".spec-harness/runs").mkdir(parents=True, exist_ok=True)
    (root / "docs/system/adr").mkdir(parents=True, exist_ok=True)
    (root / "docs/changes").mkdir(parents=True, exist_ok=True)

    _copy_if_missing("product.md", root / "docs/product/PRODUCT.md", created, root)
    _copy_if_missing("system.md", root / "docs/system/SYSTEM.md", created, root)

    config_path = root / ".spec-harness/project.yaml"
    if not config_path.exists():
        config_path.parent.mkdir(parents=True, exist_ok=True)
        config_path.write_text(
            yaml.safe_dump(build_config_proposal(root), sort_keys=False, allow_unicode=True),
            encoding="utf-8",
        )
        created.append(str(config_path.relative_to(root)))

    _ensure_gitignore(root)
    return created


def main():
    parser = argparse.ArgumentParser(description="Initialize Ink-Harness in a repository.")
    parser.add_argument("--project-root", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--detect", action="store_true")
    mode.add_argument("--proposal", action="store_true")
    mode.add_argument("--confirm", action="store_true")
    args = parser.parse_args()

    if args.detect:
        print(json.dumps(detect_project(args.project_root), indent=2, sort_keys=True))
        return 0
    if args.proposal:
        print(yaml.safe_dump(build_config_proposal(args.project_root), sort_keys=False))
        return 0
    created = initialize_project(args.project_root, confirmed=True)
    print(json.dumps({"created": created}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
