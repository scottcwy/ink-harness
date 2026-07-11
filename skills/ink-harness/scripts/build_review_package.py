#!/usr/bin/env python3
import argparse
from copy import deepcopy
from datetime import datetime
import hashlib
import json
import subprocess
import sys
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import deep_merge, load_yaml, secret_key_errors, secret_value_errors
from validate_config import validate_project_config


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
    project_root,
    project_config,
    artifact_revisions,
    blocking_findings,
):
    if gate not in {"design", "batch", "integration"}:
        raise ReviewPackageError("gate must be design, batch, or integration")
    if not reviewer:
        raise ReviewPackageError("reviewer is required")
    if gate in {"batch", "integration"} and implementer == reviewer:
        raise ReviewPackageError("implementation agent cannot approve its own batch")
    root = Path(project_root).resolve()
    head = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"],
        check=False,
        capture_output=True,
        text=True,
    )
    if head.returncode != 0:
        raise ReviewPackageError("project root must be a Git repository with a commit")
    if current_commit != head.stdout.strip():
        raise ReviewPackageError("current_commit must equal repository HEAD")
    try:
        base_config = load_yaml(project_config)
        local_path = root / ".spec-harness/local.yaml"
        if local_path.is_file():
            local_config = load_yaml(local_path)
            config_errors = validate_project_config(local_config, root, base_config=base_config)
            config = deep_merge(base_config, local_config)
        else:
            config = base_config
            config_errors = validate_project_config(config, root)
    except (OSError, ValueError) as error:
        raise ReviewPackageError(f"project configuration: {error}") from error
    if config_errors:
        raise ReviewPackageError(f"project configuration: {config_errors[0]}")
    required_checks = list(config["pre_merge"]["required"])
    role_owners = {
        "design": config["review"]["design_gate"]["owner"],
        "batch": config["review"]["batch_gate"]["owner"],
        "integration": config["review"]["integration_gate"]["owner"],
    }
    project_high_risk = list(config["merge"]["require_human_approval"])
    expected_owner = role_owners.get(gate)
    if not expected_owner:
        raise ReviewPackageError(f"{gate} gate owner is not configured")
    if reviewer != expected_owner:
        raise ReviewPackageError(f"{gate} gate reviewer must be {expected_owner}")
    secret_errors = secret_key_errors(
        {
            "evidence": evidence,
            "approvals": approvals,
            "artifact_revisions": artifact_revisions,
        }
    )
    secret_errors.extend(
        secret_value_errors(
            {
                "evidence": evidence,
                "approvals": approvals,
                "artifact_revisions": artifact_revisions,
            }
        )
    )
    if secret_errors:
        raise ReviewPackageError(secret_errors[0])
    if blocking_findings:
        raise ReviewPackageError("blocking findings must be resolved")
    if not isinstance(artifact_revisions.get("design"), int) or artifact_revisions["design"] < 1:
        raise ReviewPackageError("design artifact revision is required")
    if gate in {"batch", "integration"}:
        if not isinstance(artifact_revisions.get("plan"), int) or artifact_revisions["plan"] < 1:
            raise ReviewPackageError("plan artifact revision is required")
    if gate == "design" and not approvals.get("product"):
        raise ReviewPackageError("design gate requires product approval")
    if gate == "design" and not Path(approvals["product"]).is_file():
        raise ReviewPackageError("product approval path does not exist")
    if gate in {"batch", "integration"}:
        for required in required_checks:
            if required not in evidence:
                raise ReviewPackageError(f"{required} evidence is required")
        for name, record in evidence.items():
            if not isinstance(record, dict):
                raise ReviewPackageError(f"evidence {name} must be a mapping")
            if record.get("commit") != current_commit:
                raise ReviewPackageError(
                    f"evidence {name} was recorded for {record.get('commit')}, expected {current_commit}"
                )
            if not record.get("path"):
                raise ReviewPackageError(f"evidence {name} path is required")
            if not Path(record["path"]).is_file():
                raise ReviewPackageError(f"evidence {name} path does not exist")
            if record.get("exit_status") != 0:
                raise ReviewPackageError(f"evidence {name} exit_status must be 0")
            for field in ("timestamp", "command", "scope"):
                if not record.get(field):
                    raise ReviewPackageError(f"evidence {name} {field} is required")
            try:
                datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00"))
            except ValueError as error:
                raise ReviewPackageError(f"evidence {name} timestamp must be ISO-8601") from error

    high_risk = HIGH_RISK_CATEGORIES | set(project_high_risk)
    for risk in risks:
        if gate == "integration" and risk in high_risk and not approvals.get("human"):
            raise ReviewPackageError(f"{risk} risk requires human approval")
    if gate == "integration" and approvals.get("human") and not Path(approvals["human"]).is_file():
        raise ReviewPackageError("human approval path does not exist")

    normalized_evidence = deepcopy(evidence)
    for name, record in normalized_evidence.items():
        if isinstance(record, dict) and record.get("path") and Path(record["path"]).is_file():
            record["sha256"] = hashlib.sha256(Path(record["path"]).read_bytes()).hexdigest()
    approval_hashes = {}
    for name, path in approvals.items():
        if isinstance(path, str) and Path(path).is_file():
            approval_hashes[name] = hashlib.sha256(Path(path).read_bytes()).hexdigest()

    return {
        "gate": gate,
        "current_commit": current_commit,
        "implementer": implementer,
        "reviewer": reviewer,
        "risks": sorted(set(risks)),
        "approvals": approvals,
        "evidence": normalized_evidence,
        "required_checks": required_checks,
        "role_owners": role_owners,
        "artifact_revisions": artifact_revisions,
        "approval_hashes": approval_hashes,
        "blocking_findings": blocking_findings,
        "project_high_risk": sorted(set(project_high_risk)),
        "project_config": str(Path(project_config).resolve()),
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
