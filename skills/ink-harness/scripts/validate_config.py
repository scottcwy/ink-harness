#!/usr/bin/env python3
import argparse
import sys
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import deep_merge, load_yaml, resolve_project_path, secret_key_errors


ALLOWED_FIELDS = {
    "": {
        "version",
        "project",
        "documents",
        "change_packet",
        "commands",
        "pre_merge",
        "deep_audit",
        "safety",
        "batches",
        "worktrees",
        "review",
        "merge",
        "rollback",
    },
    "project": {"name", "default_branch", "package_manager"},
    "documents": {"product", "system", "adr_dir", "changes_dir"},
    "change_packet": {"design_file", "plan_file"},
    "commands": {"install", "test", "typecheck", "lint", "build", "affected_test"},
    "pre_merge": {"timeout_minutes", "required"},
    "deep_audit": {"schedule", "required_before_release"},
    "safety": {
        "forbidden_source_patterns",
        "forbidden_build_patterns",
        "build_output_dirs",
    },
    "batches": {
        "one_pr_per_batch",
        "independently_mergeable",
        "require_verification_matrix",
        "max_parallel",
        "parallel_requirements",
    },
    "batches.parallel_requirements": {
        "disjoint_files",
        "disjoint_public_interfaces",
        "no_unmerged_schema_dependency",
        "order_independent_behavior",
    },
    "worktrees": {"enabled", "directory", "branch_prefix"},
    "review": {"design_gate", "batch_gate", "integration_gate"},
    "review.design_gate": {"owner"},
    "review.batch_gate": {"owner"},
    "review.integration_gate": {"owner"},
    "merge": {"normal_batch", "require_human_approval"},
    "rollback": {"default", "require_explicit_plan_for"},
}

REQUIRED_SECTIONS = set(ALLOWED_FIELDS[""])
REQUIRED_COMMANDS = {"install", "test", "typecheck", "lint", "build"}
BUILT_IN_HUMAN_APPROVAL = {
    "database_migration",
    "payment",
    "security",
    "production_config",
    "breaking_public_api",
    "irreversible_data_write",
}
PROTECTED_LIST_PATHS = (
    ("safety", "forbidden_source_patterns"),
    ("safety", "forbidden_build_patterns"),
    ("merge", "require_human_approval"),
)


def _walk_unknown_fields(value, path=""):
    errors = []
    if not isinstance(value, dict):
        return errors
    allowed = ALLOWED_FIELDS.get(path)
    if allowed is not None:
        for key in value:
            if key not in allowed and not secret_key_errors({key: value[key]}, path):
                child_path = f"{path}.{key}" if path else key
                errors.append(f"{child_path}: unsupported field")
    for key, child in value.items():
        child_path = f"{path}.{key}" if path else key
        errors.extend(_walk_unknown_fields(child, child_path))
    return errors


def _nested(data, path):
    value = data
    for part in path:
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return value


def validate_project_config(data, project_root, base_config=None):
    if not isinstance(data, dict):
        return ["configuration: expected mapping"]

    candidate = deep_merge(base_config, data) if base_config is not None else data
    errors = secret_key_errors(candidate)
    errors.extend(_walk_unknown_fields(candidate))

    for section in sorted(REQUIRED_SECTIONS):
        if section not in candidate:
            errors.append(f"{section}: required")

    commands = candidate.get("commands")
    if isinstance(commands, dict):
        for name in sorted(REQUIRED_COMMANDS):
            if not commands.get(name):
                errors.append(f"commands.{name}: required")

    merge = candidate.get("merge")
    if isinstance(merge, dict):
        if merge.get("normal_batch") not in {"auto", "manual"}:
            errors.append("merge.normal_batch: expected auto or manual")
        approvals = set(merge.get("require_human_approval") or [])
        missing = sorted(BUILT_IN_HUMAN_APPROVAL - approvals)
        for category in missing:
            errors.append(f"merge.require_human_approval: missing required category {category}")

    documents = candidate.get("documents")
    if isinstance(documents, dict):
        for name in ("product", "system", "adr_dir", "changes_dir"):
            configured = documents.get(name)
            if not isinstance(configured, str) or not configured:
                errors.append(f"documents.{name}: required")
                continue
            try:
                resolved = resolve_project_path(project_root, configured)
            except ValueError as error:
                errors.append(f"documents.{name}: {error}")
                continue
            parent = resolved if name.endswith("_dir") else resolved.parent
            if not parent.exists():
                errors.append(f"documents.{name}: parent directory does not exist")

    if base_config is not None:
        for path in PROTECTED_LIST_PATHS:
            protected = set(_nested(base_config, path) or [])
            configured = set(_nested(candidate, path) or [])
            if not protected.issubset(configured):
                errors.append(
                    f"{'.'.join(path)}: local override cannot remove protected values"
                )

    return sorted(set(errors))


def main():
    parser = argparse.ArgumentParser(description="Validate an Ink-Harness project adapter.")
    parser.add_argument("config")
    parser.add_argument("--project-root", required=True)
    parser.add_argument("--base-config")
    args = parser.parse_args()

    try:
        data = load_yaml(args.config)
        base = load_yaml(args.base_config) if args.base_config else None
    except (OSError, ValueError) as error:
        print(f"configuration: {error}", file=sys.stderr)
        return 1

    errors = validate_project_config(data, args.project_root, base_config=base)
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    print("Ink-Harness project configuration is valid.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
