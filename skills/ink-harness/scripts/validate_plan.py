#!/usr/bin/env python3
import argparse
import itertools
import re
import sys
from pathlib import Path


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


def validate_plan(plan_path, design_path):
    try:
        plan_metadata, plan_body, plan_headings = parse_markdown_artifact(plan_path)
        design_metadata, design_body, _ = parse_markdown_artifact(design_path)
    except (OSError, ValueError) as error:
        return [f"artifact: {error}"]

    errors = []
    if plan_metadata.get("status") not in ALLOWED_STATES:
        errors.append("status: expected planned, in_progress, blocked, verified, or merged")
    expected_revision = design_metadata.get("revision")
    actual_revision = plan_metadata.get("design_revision")
    if actual_revision != expected_revision:
        errors.append(f"design_revision: expected {expected_revision}, got {actual_revision}")
    if design_metadata.get("status") != "frozen":
        errors.append("design: implementation requires frozen status")

    for required in ("Source", "Dependency Graph", "Final Integration Gate"):
        if required not in plan_headings:
            errors.append(f"heading: missing {required}")

    design_criteria = set(
        re.findall(r"\bAC-[A-Z0-9-]+\b", section_text(design_body, "Acceptance Criteria"))
    )
    batches = _batch_sections(plan_body)
    if not batches:
        errors.append("batches: at least one Batch is required")
    for batch_id, batch_body in batches:
        for heading in REQUIRED_BATCH_HEADINGS:
            if not re.search(rf"^### {re.escape(heading)}\s*$", batch_body, re.MULTILINE):
                errors.append(f"Batch {batch_id}: missing {heading}")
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
    return sorted(set(errors))


def batches_are_parallel_safe(batches):
    errors = []
    for first, second in itertools.combinations(batches, 2):
        pair = f"{first.get('id', '?')}/{second.get('id', '?')}"
        shared_files = sorted(set(first.get("files", [])) & set(second.get("files", [])))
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
        if not first.get("order_independent", True) or not second.get("order_independent", True):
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
