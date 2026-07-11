#!/usr/bin/env python3
import argparse
import itertools
import posixpath
import re
import sys
from pathlib import Path

import yaml


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import parse_markdown_artifact, section_text


ALLOWED_STATES = {"planned", "in_progress", "blocked", "verified", "merged"}
REQUIRED_BATCH_HEADINGS = (
    "Goal",
    "Acceptance Criteria",
    "Files And Boundaries",
    "Interfaces",
    "Verification",
    "Documentation Impact",
    "Risk And Rollback",
    "Execution Record",
)


def _batch_sections(body):
    matches = list(re.finditer(r"^## Batch (B-[A-Z0-9-]+)\s*$", body, re.MULTILINE))
    result = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        result.append((match.group(1), body[match.end():end]))
    return result


def _batch_metadata(batch_id, batch_body):
    match = re.search(
        r"```yaml batch-metadata\s*\n(.*?)```",
        batch_body,
        re.DOTALL,
    )
    if not match:
        return None, f"Batch {batch_id}: missing batch-metadata"
    try:
        metadata = yaml.safe_load(match.group(1))
    except yaml.YAMLError as error:
        return None, f"Batch {batch_id}: invalid batch-metadata: {error}"
    if not isinstance(metadata, dict):
        return None, f"Batch {batch_id}: batch-metadata must be a mapping"
    return metadata, None


def _dependency_cycle(graph):
    state = {}
    stack = []

    def visit(batch_id):
        state[batch_id] = "visiting"
        stack.append(batch_id)
        for dependency in sorted(graph.get(batch_id, [])):
            if dependency not in graph:
                continue
            if state.get(dependency) == "visiting":
                start = stack.index(dependency)
                return stack[start:] + [dependency]
            if state.get(dependency) is None:
                cycle = visit(dependency)
                if cycle:
                    return cycle
        stack.pop()
        state[batch_id] = "visited"
        return None

    for batch_id in sorted(graph):
        if state.get(batch_id) is None:
            cycle = visit(batch_id)
            if cycle:
                return cycle
    return None


def _depends_on(batch_id, target_id, graph):
    pending = list(graph.get(batch_id, []))
    visited = set()
    while pending:
        dependency = pending.pop()
        if dependency == target_id:
            return True
        if dependency in visited:
            continue
        visited.add(dependency)
        pending.extend(graph.get(dependency, []))
    return False


def validate_plan(plan_path, design_path):
    try:
        plan_metadata, plan_body, plan_headings = parse_markdown_artifact(plan_path)
        design_metadata, design_body, _ = parse_markdown_artifact(design_path)
    except (OSError, ValueError) as error:
        return [f"artifact: {error}"]

    errors = []
    if "example" in str(plan_metadata.get("change_id", "")).lower() or re.search(
        r"\bAC-EXAMPLE", plan_body, re.IGNORECASE
    ):
        errors.append("artifact: unresolved example token")
    if plan_metadata.get("status") not in ALLOWED_STATES:
        errors.append("status: expected planned, in_progress, blocked, verified, or merged")
    if not isinstance(plan_metadata.get("revision"), int) or plan_metadata["revision"] < 1:
        errors.append("revision: plan requires a positive revision")
    expected_revision = design_metadata.get("revision")
    actual_revision = plan_metadata.get("design_revision")
    if actual_revision != expected_revision:
        errors.append(f"design_revision: expected {expected_revision}, got {actual_revision}")
    expected_change_id = design_metadata.get("change_id")
    actual_change_id = plan_metadata.get("change_id")
    if actual_change_id != expected_change_id:
        errors.append(f"change_id: expected {expected_change_id}, got {actual_change_id}")
    if design_metadata.get("status") != "frozen":
        errors.append("design: implementation requires frozen status")

    for required in ("Source", "Dependency Graph", "Final Integration Gate"):
        if required not in plan_headings:
            errors.append(f"heading: missing {required}")

    design_criteria = set(
        re.findall(r"\bAC-[A-Z0-9-]+\b", section_text(design_body, "Acceptance Criteria"))
    )
    batch_sections = _batch_sections(plan_body)
    if not batch_sections:
        errors.append("batches: at least one Batch is required")
    parsed_batches = []
    batch_ids = []
    covered_criteria = set()
    for batch_id, batch_body in batch_sections:
        batch_ids.append(batch_id)
        for heading in REQUIRED_BATCH_HEADINGS:
            section_match = re.search(
                rf"^### {re.escape(heading)}\s*$\n(.*?)(?=^### |^## |\Z)",
                batch_body,
                re.MULTILINE | re.DOTALL,
            )
            if not section_match:
                errors.append(f"Batch {batch_id}: missing {heading}")
            elif not section_match.group(1).strip():
                errors.append(f"Batch {batch_id}: empty {heading}")
        metadata, metadata_error = _batch_metadata(batch_id, batch_body)
        if metadata_error:
            errors.append(metadata_error)
            metadata = {}
        if metadata.get("id") != batch_id:
            errors.append(f"Batch {batch_id}: batch-metadata id must match heading")
        metadata["id"] = batch_id
        for list_field in (
            "depends_on",
            "files",
            "interfaces",
            "schema_changes",
            "schema_dependencies",
            "config_changes",
            "config_dependencies",
            "acceptance_criteria",
        ):
            if not isinstance(metadata.get(list_field), list):
                errors.append(f"Batch {batch_id}: {list_field} must be a list")
                metadata[list_field] = []
            elif not all(
                isinstance(item, str) and bool(item.strip())
                for item in metadata[list_field]
            ):
                errors.append(
                    f"Batch {batch_id}: {list_field} items must be non-empty strings"
                )
                metadata[list_field] = [
                    item
                    for item in metadata[list_field]
                    if isinstance(item, str) and item.strip()
                ]
        normalized_files = []
        invalid_file_path = False
        for file_path in metadata["files"]:
            normalized = posixpath.normpath(file_path)
            if (
                posixpath.isabs(file_path)
                or "\\" in file_path
                or normalized in {"", ".", ".."}
                or normalized.startswith("../")
            ):
                invalid_file_path = True
                continue
            normalized_files.append(normalized)
        if invalid_file_path:
            errors.append(f"Batch {batch_id}: files must be project-relative paths")
        metadata["files"] = normalized_files
        if not normalized_files:
            errors.append(
                f"Batch {batch_id}: files must contain at least one project-relative path"
            )
        parallel_group = metadata.get("parallel_group")
        if parallel_group is not None and not (
            isinstance(parallel_group, str) and parallel_group.strip()
        ):
            errors.append(
                f"Batch {batch_id}: parallel_group must be a non-empty string or null"
            )
            metadata["parallel_group"] = None
        if metadata.get("order_independent") is not True:
            metadata["order_independent"] = False
        execution = metadata.get("execution")
        if not isinstance(execution, dict):
            errors.append(f"Batch {batch_id}: execution must be a mapping")
            execution = {}
        if plan_metadata.get("status") in {"verified", "merged"}:
            if not all(execution.get(field) for field in ("pr", "commit", "review", "ci")):
                errors.append(
                    f"Batch {batch_id}: verified plan requires PR, commit, review, and CI evidence"
                )
        if plan_metadata.get("status") == "merged":
            if not execution.get("merge_commit") or not execution.get("merged_at"):
                errors.append(
                    f"Batch {batch_id}: merged plan requires merge_commit and merged_at evidence"
                )
        parsed_batches.append(metadata)

        criteria_match = re.search(
            r"^### Acceptance Criteria\s*$\n(.*?)(?=^### |\Z)",
            batch_body,
            re.MULTILINE | re.DOTALL,
        )
        criteria = set(re.findall(r"\bAC-[A-Z0-9-]+\b", criteria_match.group(1) if criteria_match else ""))
        if not criteria:
            errors.append(f"Batch {batch_id}: missing acceptance criteria")
        for criterion in sorted(criteria - design_criteria):
            errors.append(f"Batch {batch_id}: unknown acceptance criterion {criterion}")
        declared_criteria = set(metadata.get("acceptance_criteria", []))
        if criteria != declared_criteria:
            errors.append(f"Batch {batch_id}: metadata acceptance criteria must match section")
        covered_criteria.update(declared_criteria)

    for duplicate in sorted({batch_id for batch_id in batch_ids if batch_ids.count(batch_id) > 1}):
        errors.append(f"batches: duplicate Batch ID {duplicate}")
    known_ids = set(batch_ids)
    for metadata in parsed_batches:
        for dependency in metadata.get("depends_on", []):
            if dependency not in known_ids:
                errors.append(f"Batch {metadata['id']}: unknown dependency {dependency}")
    dependency_graph = {
        metadata["id"]: list(metadata.get("depends_on", [])) for metadata in parsed_batches
    }
    cycle = _dependency_cycle(dependency_graph)
    if cycle:
        errors.append(f"dependencies: cycle detected {' -> '.join(cycle)}")
    for criterion in sorted(design_criteria - covered_criteria):
        errors.append(f"Acceptance Criteria: no Batch covers {criterion}")

    groups = {}
    for metadata in parsed_batches:
        group = metadata.get("parallel_group")
        if group:
            groups.setdefault(group, []).append(metadata)
    for group_batches in groups.values():
        if len(group_batches) > 1:
            for first, second in itertools.combinations(group_batches, 2):
                first_id = first["id"]
                second_id = second["id"]
                if _depends_on(first_id, second_id, dependency_graph) or _depends_on(
                    second_id, first_id, dependency_graph
                ):
                    errors.append(
                        f"{first_id}/{second_id}: logical dependency prevents parallel execution"
                    )
            _, parallel_errors = batches_are_parallel_safe(group_batches)
            errors.extend(parallel_errors)
    return sorted(set(errors))


def batches_are_parallel_safe(batches):
    errors = []
    for first, second in itertools.combinations(batches, 2):
        pair = f"{first.get('id', '?')}/{second.get('id', '?')}"
        first_files = {
            posixpath.normpath(path)
            for path in first.get("files", [])
            if isinstance(path, str)
        }
        second_files = {
            posixpath.normpath(path)
            for path in second.get("files", [])
            if isinstance(path, str)
        }
        shared_files = sorted(first_files & second_files)
        if shared_files:
            errors.append(f"{pair}: shared files {', '.join(shared_files)}")
        shared_interfaces = sorted(
            set(first.get("interfaces", [])) & set(second.get("interfaces", []))
        )
        if shared_interfaces:
            errors.append(f"{pair}: shared public interfaces {', '.join(shared_interfaces)}")
        dependencies = sorted(
            (set(first.get("schema_changes", [])) & set(second.get("schema_dependencies", [])))
            | (set(second.get("schema_changes", [])) & set(first.get("schema_dependencies", [])))
        )
        if dependencies:
            errors.append(f"{pair}: unmerged schema dependency {', '.join(dependencies)}")
        config_dependencies = sorted(
            (set(first.get("config_changes", [])) & set(second.get("config_dependencies", [])))
            | (set(second.get("config_changes", [])) & set(first.get("config_dependencies", [])))
        )
        if config_dependencies:
            errors.append(f"{pair}: unmerged config dependency {', '.join(config_dependencies)}")
        shared_criteria = sorted(
            set(first.get("acceptance_criteria", [])) & set(second.get("acceptance_criteria", []))
        )
        if shared_criteria:
            errors.append(f"{pair}: shared acceptance criteria {', '.join(shared_criteria)}")
        if not first.get("order_independent", False) or not second.get(
            "order_independent", False
        ):
            errors.append(f"{pair}: merge order changes behavior")
    return not errors, errors


def main():
    parser = argparse.ArgumentParser(description="Validate an Ink-Harness Implementation Plan.")
    parser.add_argument("plan")
    parser.add_argument("--design", required=True)
    args = parser.parse_args()
    errors = validate_plan(args.plan, args.design)
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    print("Ink-Harness Implementation Plan is valid.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
