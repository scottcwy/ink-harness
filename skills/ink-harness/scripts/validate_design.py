#!/usr/bin/env python3
import argparse
import re
import sys
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import parse_markdown_artifact, section_text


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


def validate_design(path):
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

    missing = sorted(REQUIRED_HEADINGS - set(headings))
    for heading in missing:
        errors.append(f"heading: missing {heading}")

    if PLACEHOLDER_PATTERN.search(body):
        errors.append("artifact: unfinished placeholder marker")

    acceptance = section_text(body, "Acceptance Criteria")
    criteria = set(re.findall(r"\bAC-[A-Z0-9-]+\b", acceptance))
    if not criteria:
        errors.append("Acceptance Criteria: at least one AC ID is required")
    matrix = section_text(body, "Verification Matrix")
    for criterion in sorted(criteria):
        if criterion not in matrix:
            errors.append(f"Verification Matrix: missing {criterion}")
    return sorted(set(errors))


def main():
    parser = argparse.ArgumentParser(description="Validate an Ink-Harness Implementation Design.")
    parser.add_argument("path")
    args = parser.parse_args()
    errors = validate_design(args.path)
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    print("Ink-Harness Implementation Design is valid.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
