#!/usr/bin/env python3
import argparse
from datetime import date, datetime
import re
import sys
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import parse_markdown_artifact, resolve_project_path, section_text


ALLOWED_STATES = {"draft", "frozen", "superseded"}
REQUIRED_HEADINGS = {
    "Context Manifest",
    "Product Delta",
    "Problem",
    "Goals",
    "Non-Goals",
    "Behavior And Invariants",
    "Technical Design",
    "Acceptance Criteria",
    "Verification Matrix",
    "Rollout And Rollback",
    "Amendments",
}
PLACEHOLDER_PATTERN = re.compile(r"\b(TODO|TBD|FIXME)\b|\[TODO", re.IGNORECASE)


def _valid_approval_date(value):
    if isinstance(value, (date, datetime)):
        return True
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


def _matrix_rows(matrix):
    rows = []
    for line in matrix.splitlines():
        if not line.strip().startswith("|"):
            continue
        columns = [column.strip() for column in line.strip().strip("|").split("|")]
        if not columns or columns[0] in {"Acceptance Criterion", "---"}:
            continue
        if all(set(column) <= {"-", ":"} for column in columns):
            continue
        rows.append(columns)
    return rows


def validate_design(path, project_root=None):
    try:
        metadata, body, headings = parse_markdown_artifact(path)
    except (OSError, ValueError) as error:
        return [f"artifact: {error}"]

    errors = []
    status = metadata.get("status")
    if status not in ALLOWED_STATES:
        errors.append("status: expected draft, frozen, or superseded")
    if status == "frozen":
        revision = metadata.get("revision")
        if not isinstance(revision, int) or revision < 1:
            errors.append("revision: frozen design requires a positive revision")
        if not metadata.get("approved_at") or not metadata.get("approved_by"):
            errors.append("approval: frozen design requires approved_at and approved_by")
        else:
            if not _valid_approval_date(metadata.get("approved_at")):
                errors.append("approved_at: expected ISO date or datetime")
            if not isinstance(metadata.get("approved_by"), str) or not metadata["approved_by"].strip():
                errors.append("approved_by: expected non-empty string")

    missing = sorted(REQUIRED_HEADINGS - set(headings))
    for heading in missing:
        errors.append(f"heading: missing {heading}")

    if PLACEHOLDER_PATTERN.search(body):
        errors.append("artifact: unfinished placeholder marker")
    if "example" in str(metadata.get("change_id", "")).lower() or re.search(
        r"\b(?:AC|PRODUCT)-EXAMPLE", body, re.IGNORECASE
    ):
        errors.append("artifact: unresolved example token")

    acceptance = section_text(body, "Acceptance Criteria")
    criteria = set(re.findall(r"\bAC-[A-Z0-9-]+\b", acceptance))
    if not criteria:
        errors.append("Acceptance Criteria: at least one AC ID is required")
    matrix = section_text(body, "Verification Matrix")
    matrix_by_criterion = {}
    allowed_decisions = {"required", "skipped", "not_applicable"}
    for columns in _matrix_rows(matrix):
        if len(columns) != 5:
            errors.append("Verification Matrix: each row requires criterion, Unit, API/Integration, E2E, and Reason")
            continue
        criterion, unit, api, e2e, reason = columns
        matrix_by_criterion[criterion] = columns
        for label, decision in (("Unit", unit), ("API/Integration", api), ("E2E", e2e)):
            if decision not in allowed_decisions:
                errors.append(
                    f"Verification Matrix {criterion}: {label} decision must be required, skipped, or not_applicable"
                )
        if not ({unit, api, e2e} & {"required"}):
            errors.append(f"Verification Matrix {criterion}: at least one test layer must be required")
        if any(decision in {"skipped", "not_applicable"} for decision in (unit, api, e2e)) and not reason:
            errors.append(f"Verification Matrix {criterion}: skipped layers require a reason")
    for criterion in sorted(criteria):
        if criterion not in matrix_by_criterion:
            errors.append(f"Verification Matrix: missing {criterion}")

    if project_root is not None:
        manifest = section_text(body, "Context Manifest")
        references = re.findall(r"`([^`]+)`", manifest)
        if not references:
            errors.append("Context Manifest: at least one source path is required")
        for reference in references:
            try:
                resolved = resolve_project_path(project_root, reference)
            except ValueError as error:
                errors.append(f"Context Manifest: {reference} {error}")
                continue
            if not resolved.exists():
                errors.append(f"Context Manifest: missing {reference}")
    return sorted(set(errors))


def main():
    parser = argparse.ArgumentParser(description="Validate an Ink-Harness Implementation Design.")
    parser.add_argument("path")
    parser.add_argument("--project-root")
    args = parser.parse_args()
    errors = validate_design(args.path, project_root=args.project_root)
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    print("Ink-Harness Implementation Design is valid.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
