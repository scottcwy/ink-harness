#!/usr/bin/env python3
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml


SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
TEMPLATE_DIR = SKILL_ROOT / "assets" / "templates"
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import load_yaml, resolve_project_path
from validate_config import validate_project_config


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
    package_manager = "pnpm" if (root / "pnpm-workspace.yaml").exists() or (root / "pnpm-lock.yaml").exists() else "npm"
    if (root / "yarn.lock").exists():
        package_manager = "yarn"
    languages = []
    for marker, language in (
        ("package.json", "javascript/typescript"),
        ("pyproject.toml", "python"),
        ("requirements.txt", "python"),
        ("Cargo.toml", "rust"),
        ("go.mod", "go"),
    ):
        if (root / marker).exists() and language not in languages:
            languages.append(language)
    worktree_directory = None
    for candidate in (".worktrees", "worktrees"):
        if (root / candidate).is_dir():
            worktree_directory = candidate
            break
    safety = detect_instruction_safety(root)
    return {
        "name": package.get("name") or root.name,
        "default_branch": _default_branch(root),
        "package_manager": package_manager,
        "scripts": package.get("scripts") or {},
        "languages": languages,
        "worktree_directory": worktree_directory,
        "safety": safety,
        "has_product": (root / "docs/product/PRODUCT.md").is_file(),
        "has_system": (root / "docs/system/SYSTEM.md").is_file(),
    }


def detect_instruction_safety(root):
    instruction_paths = (
        root / "AGENTS.md",
        root / "CLAUDE.md",
        root / ".github/copilot-instructions.md",
    )
    safety_words = re.compile(
        r"never|must not|forbid|forbidden|prohibit|ban|禁止|杜绝|千万不要|红线",
        re.IGNORECASE,
    )
    domain_pattern = re.compile(r"\b(?:[a-z0-9-]+\.)+[a-z]{2,}\b", re.IGNORECASE)
    source_patterns = set()
    build_patterns = set()
    for path in instruction_paths:
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not safety_words.search(line):
                continue
            domains = domain_pattern.findall(line)
            if not domains:
                continue
            lowered = line.lower()
            source_context = any(word in lowered for word in ("source", "code", "源码", "代码"))
            build_context = any(word in lowered for word in ("build", "artifact", "compile", "产物", "构建", "编译"))
            if source_context or not build_context:
                source_patterns.update(domains)
            if build_context or not source_context:
                build_patterns.update(domains)
    return {
        "forbidden_source_patterns": sorted(source_patterns),
        "forbidden_build_patterns": sorted(build_patterns),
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
            "forbidden_source_patterns": detected["safety"]["forbidden_source_patterns"],
            "forbidden_build_patterns": detected["safety"]["forbidden_build_patterns"],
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


def _gitignore_content(root):
    entry = ".spec-harness/local.yaml"
    path = root / ".gitignore"
    content = path.read_text(encoding="utf-8") if path.exists() else ""
    if entry in content.splitlines():
        return None
    separator = "\n" if content and not content.endswith("\n") else ""
    return f"{content}{separator}{entry}\n".encode("utf-8")


def _document_paths(root, config):
    documents = config["documents"]
    return {
        "product": resolve_project_path(root, documents["product"]),
        "system": resolve_project_path(root, documents["system"]),
        "adr_dir": resolve_project_path(root, documents["adr_dir"]),
        "changes_dir": resolve_project_path(root, documents["changes_dir"]),
    }


def _validate_adapter_in_shadow(config):
    with tempfile.TemporaryDirectory() as tempdir:
        shadow = Path(tempdir)
        try:
            paths = _document_paths(shadow, config)
        except (KeyError, TypeError, ValueError):
            paths = None
        if paths is not None:
            paths["product"].parent.mkdir(parents=True, exist_ok=True)
            paths["system"].parent.mkdir(parents=True, exist_ok=True)
            paths["adr_dir"].mkdir(parents=True, exist_ok=True)
            paths["changes_dir"].mkdir(parents=True, exist_ok=True)
        errors = validate_project_config(config, shadow)
    return errors


def _validate_generated_proposal(proposal):
    errors = _validate_adapter_in_shadow(proposal)
    if errors:
        raise ValueError("invalid generated project adapter: " + "; ".join(errors))


def _preflight(root, proposal):
    if not root.is_dir():
        raise FileNotFoundError(f"project root is not a directory: {root}")
    config_path = root / ".spec-harness/project.yaml"
    if config_path.exists() and not config_path.is_file():
        raise FileExistsError(f"required file path is not a file: {config_path}")
    if config_path.is_file():
        try:
            config = load_yaml(config_path)
        except (OSError, ValueError) as error:
            raise ValueError(f"invalid existing project adapter: {error}") from error
        errors = _validate_adapter_in_shadow(config)
        if errors:
            raise ValueError("invalid existing project adapter: " + "; ".join(errors))
    else:
        _validate_generated_proposal(proposal)
        config = proposal

    paths = _document_paths(root, config)
    leaf_directories = {
        root / ".spec-harness",
        root / ".spec-harness/runs",
        paths["product"].parent,
        paths["system"].parent,
        paths["adr_dir"],
        paths["changes_dir"],
    }
    required_directories = set()
    for leaf in leaf_directories:
        current = leaf
        while current != root:
            required_directories.add(current)
            current = current.parent
    for directory in sorted(required_directories, key=lambda value: (len(value.parts), str(value))):
        if directory.exists() and not directory.is_dir():
            raise FileExistsError(f"required directory path is a file: {directory}")
    for file_path in (paths["product"], paths["system"], root / ".gitignore"):
        if file_path.exists() and not file_path.is_file():
            raise FileExistsError(f"required file path is not a file: {file_path}")
    for template_name in ("product.md", "system.md"):
        template = TEMPLATE_DIR / template_name
        if not template.is_file():
            raise FileNotFoundError(f"missing initialization template: {template}")
    return config, paths, required_directories


def _stage_atomic_write(destination, content):
    descriptor, temp_name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.ink-harness-",
    )
    staged = Path(temp_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        if destination.is_file():
            staged.chmod(destination.stat().st_mode)
        return staged
    except Exception:
        staged.unlink(missing_ok=True)
        raise


def _remove_created_directories(created_directories):
    for path in sorted(created_directories, key=lambda value: len(value.parts), reverse=True):
        if path.exists() and path.is_dir():
            try:
                path.rmdir()
            except OSError:
                pass


def initialize_project(project_root, confirmed=False):
    root = Path(project_root).resolve()
    if not confirmed:
        raise ConfirmationRequired("Tech Lead confirmation is required before initialization")

    proposal = build_config_proposal(root)
    config, paths, required_directories = _preflight(root, proposal)
    created = []
    created_directories = []
    config_path = root / ".spec-harness/project.yaml"
    gitignore = root / ".gitignore"
    writes = []
    if not paths["product"].exists():
        writes.append(
            (
                paths["product"],
                (TEMPLATE_DIR / "product.md").read_bytes(),
                "docs",
            )
        )
    if not paths["system"].exists():
        writes.append(
            (
                paths["system"],
                (TEMPLATE_DIR / "system.md").read_bytes(),
                "docs",
            )
        )
    if not config_path.exists():
        writes.append(
            (
                config_path,
                yaml.safe_dump(
                    config,
                    sort_keys=False,
                    allow_unicode=True,
                ).encode("utf-8"),
                "config",
            )
        )
    gitignore_content = _gitignore_content(root)
    if gitignore_content is not None:
        writes.append((gitignore, gitignore_content, None))

    originals = {
        destination: destination.read_bytes() if destination.is_file() else None
        for destination, _, _ in writes
    }
    staged_writes = []
    committed = []
    try:
        for directory in sorted(
            required_directories, key=lambda value: (len(value.parts), str(value))
        ):
            if not directory.exists():
                directory.mkdir()
                created_directories.append(directory)

        for destination, content, category in writes:
            staged_writes.append(
                (destination, _stage_atomic_write(destination, content), category)
            )

        for destination, staged, category in staged_writes:
            staged.replace(destination)
            committed.append(destination)
            if category in {"docs", "config"}:
                created.append(str(destination.relative_to(root)))
    except Exception:
        for _, staged, _ in staged_writes:
            staged.unlink(missing_ok=True)
        for destination in reversed(committed):
            original = originals[destination]
            if original is None:
                destination.unlink(missing_ok=True)
            else:
                restored = _stage_atomic_write(destination, original)
                restored.replace(destination)
        _remove_created_directories(created_directories)
        raise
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
