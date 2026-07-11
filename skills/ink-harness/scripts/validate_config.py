#!/usr/bin/env python3
import argparse
import json
import sys
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import (
    deep_merge,
    load_yaml,
    resolve_project_path,
    secret_key_errors,
    secret_value_errors,
    validate_schema,
)


SCHEMA_PATH = SCRIPT_DIR.parent / "schemas" / "project.schema.json"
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

    local_errors = []
    if base_config is not None:
        for key in data:
            if key != "worktrees":
                local_errors.append(f"{key}: local override supports only worktrees.directory")
        worktrees_override = data.get("worktrees", {})
        if not isinstance(worktrees_override, dict):
            local_errors.append("worktrees: local override must be a mapping")
        else:
            for key in worktrees_override:
                if key != "directory":
                    local_errors.append(
                        f"worktrees.{key}: local override supports only worktrees.directory"
                    )
    candidate = deep_merge(base_config, data) if base_config is not None else data
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    errors = list(local_errors)
    errors.extend(secret_key_errors(candidate))
    errors.extend(secret_value_errors(candidate))
    errors.extend(validate_schema(candidate, schema))

    merge = candidate.get("merge")
    if isinstance(merge, dict):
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

    pre_merge = candidate.get("pre_merge")
    if isinstance(pre_merge, dict) and "safety_scan" not in (pre_merge.get("required") or []):
        errors.append("pre_merge.required: must include safety_scan")

    review = candidate.get("review")
    if isinstance(review, dict):
        owners = []
        for gate in ("design_gate", "batch_gate", "integration_gate"):
            value = review.get(gate)
            if isinstance(value, dict) and value.get("owner"):
                owners.append(value["owner"])
        if len(owners) == 3 and len(set(owners)) != 3:
            errors.append("review: gate owners must be distinct")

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
