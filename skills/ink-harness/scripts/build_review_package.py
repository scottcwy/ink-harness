#!/usr/bin/env python3
import argparse
import json
import sys
from pathlib import Path


HIGH_RISK_CATEGORIES = {
    "database_migration",
    "payment",
    "security",
    "production_config",
    "breaking_public_api",
    "irreversible_data_write",
}


class ReviewPackageError(ValueError):
    pass


def build_review_package(
    *,
    gate,
    current_commit,
    implementer,
    reviewer,
    evidence,
    risks,
    approvals,
):
    if gate not in {"design", "batch", "integration"}:
        raise ReviewPackageError("gate must be design, batch, or integration")
    if not reviewer:
        raise ReviewPackageError("reviewer is required")
    if gate == "design" and not approvals.get("product"):
        raise ReviewPackageError("design gate requires product approval")
    if gate in {"batch", "integration"} and implementer == reviewer:
        raise ReviewPackageError("implementation agent cannot approve its own batch")
    if gate in {"batch", "integration"}:
        for required in ("tests", "safety_scan"):
            if required not in evidence:
                raise ReviewPackageError(f"{required} evidence is required")
        for name, record in evidence.items():
            if record.get("commit") != current_commit:
                raise ReviewPackageError(
                    f"evidence {name} was recorded for {record.get('commit')}, expected {current_commit}"
                )
            if not record.get("path"):
                raise ReviewPackageError(f"evidence {name} path is required")

    for risk in risks:
        if risk in HIGH_RISK_CATEGORIES and not approvals.get("human"):
            raise ReviewPackageError(f"{risk} risk requires human approval")

    return {
        "gate": gate,
        "current_commit": current_commit,
        "implementer": implementer,
        "reviewer": reviewer,
        "risks": sorted(set(risks)),
        "approvals": approvals,
        "evidence": evidence,
        "status": "ready_for_review",
    }


def main():
    parser = argparse.ArgumentParser(description="Build an Ink-Harness review package.")
    parser.add_argument("--input", required=True, help="JSON file containing review inputs")
    parser.add_argument("--output", required=True, help="Destination JSON file")
    args = parser.parse_args()

    try:
        payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
        package = build_review_package(**payload)
    except (OSError, json.JSONDecodeError, TypeError, ReviewPackageError) as error:
        print(f"review package: {error}", file=sys.stderr)
        return 1

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(package, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
