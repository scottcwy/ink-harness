#!/usr/bin/env python3
import argparse
from copy import deepcopy
from datetime import datetime
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import (
    deep_merge,
    load_yaml,
    parse_markdown_artifact,
    secret_key_errors,
    secret_value_errors,
)
from validate_config import validate_project_config
from validate_design import validate_design
from validate_plan import validate_plan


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


def _project_file(root, path, label):
    candidate = Path(path)
    resolved = candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as error:
        raise ReviewPackageError(f"{label} path must be inside project root") from error
    if not resolved.is_file():
        raise ReviewPackageError(f"{label} path does not exist")
    return resolved


def _require_head_blob(root, path, label):
    relative = path.relative_to(root).as_posix()
    result = subprocess.run(
        ["git", "-C", str(root), "show", f"HEAD:{relative}"],
        check=False,
        capture_output=True,
    )
    if result.returncode != 0 or result.stdout != path.read_bytes():
        raise ReviewPackageError(f"{label} must match repository HEAD")


def _artifact_state(root, design_path, plan_path, gate):
    design_file = _project_file(root, design_path, "design artifact")
    _require_head_blob(root, design_file, "design artifact")
    try:
        design, _, _ = parse_markdown_artifact(design_file)
    except (OSError, ValueError) as error:
        raise ReviewPackageError(f"design artifact: {error}") from error
    change_id = design.get("change_id")
    design_revision = design.get("revision")
    if not isinstance(change_id, str) or not change_id.strip():
        raise ReviewPackageError("design artifact change_id is required")
    if design.get("status") != "frozen":
        raise ReviewPackageError("design artifact must be frozen")
    if not isinstance(design_revision, int) or design_revision < 1:
        raise ReviewPackageError("design artifact revision is required")
    design_risks = design.get("risks") or []
    if not isinstance(design_risks, list) or not all(
        isinstance(risk, str) and risk.strip() for risk in design_risks
    ):
        raise ReviewPackageError("design artifact risks must be a string list")

    revisions = {"design": design_revision}
    paths = {"design": str(design_file)}
    hashes = {"design": hashlib.sha256(design_file.read_bytes()).hexdigest()}
    plan_batch_ids = set()
    if gate in {"batch", "integration"}:
        if not plan_path:
            raise ReviewPackageError("plan artifact path is required")
        plan_file = _project_file(root, plan_path, "plan artifact")
        _require_head_blob(root, plan_file, "plan artifact")
        try:
            plan, plan_body, _ = parse_markdown_artifact(plan_file)
        except (OSError, ValueError) as error:
            raise ReviewPackageError(f"plan artifact: {error}") from error
        plan_revision = plan.get("revision")
        if plan.get("change_id") != change_id:
            raise ReviewPackageError(f"plan artifact change_id must be {change_id}")
        if plan.get("design_revision") != design_revision:
            raise ReviewPackageError(
                f"plan artifact design_revision must be {design_revision}"
            )
        if not isinstance(plan_revision, int) or plan_revision < 1:
            raise ReviewPackageError("plan artifact revision is required")
        revisions["plan"] = plan_revision
        plan_batch_ids = set(
            re.findall(r"^## Batch (B-[A-Z0-9-]+)\s*$", plan_body, re.MULTILINE)
        )
        paths["plan"] = str(plan_file)
        hashes["plan"] = hashlib.sha256(plan_file.read_bytes()).hexdigest()
    return (
        change_id,
        revisions,
        paths,
        hashes,
        sorted(set(design_risks)),
        plan_batch_ids,
    )


def _approval_record(root, path, label, role, change_id, revisions, required_risks=()):
    approval_file = _project_file(root, path, f"{label} approval")
    try:
        record = load_yaml(approval_file)
    except (OSError, ValueError) as error:
        raise ReviewPackageError(f"{label} approval record: {error}") from error
    errors = secret_key_errors(record)
    errors.extend(secret_value_errors(record))
    if errors:
        raise ReviewPackageError(f"{label} approval record {errors[0]}")
    for field in ("actor", "role", "approved_at", "change_id", "decision"):
        value = record.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ReviewPackageError(
                f"{label} approval record {field} must be a non-empty string"
            )
    if record["decision"] != "approved":
        raise ReviewPackageError(f"{label} approval record decision must be approved")
    if record["role"] != role:
        raise ReviewPackageError(f"{label} approval record role must be {role}")
    if record["change_id"] != change_id:
        raise ReviewPackageError(
            f"{label} approval record change_id must be {change_id}"
        )
    try:
        datetime.fromisoformat(record["approved_at"].replace("Z", "+00:00"))
    except ValueError as error:
        raise ReviewPackageError(
            f"{label} approval record approved_at must be ISO-8601"
        ) from error
    record_revisions = record.get("artifact_revisions")
    if not isinstance(record_revisions, dict):
        raise ReviewPackageError(f"{label} approval record artifact_revisions must be a mapping")
    for artifact, revision in revisions.items():
        if record_revisions.get(artifact) != revision:
            raise ReviewPackageError(
                f"{label} approval record {artifact} revision must be {revision}"
            )
    covered_risks = record.get("risks")
    if not isinstance(covered_risks, list) or not all(
        isinstance(risk, str) and risk for risk in covered_risks
    ):
        raise ReviewPackageError(f"{label} approval record risks must be a string list")
    for risk in required_risks:
        if risk not in covered_risks:
            raise ReviewPackageError(
                f"{label} approval record does not cover risk {risk}"
            )
    return {
        "path": str(approval_file),
        "record": record,
        "sha256": hashlib.sha256(approval_file.read_bytes()).hexdigest(),
    }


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
    blocking_findings,
    design_path,
    plan_path=None,
    artifact_revisions=None,
    batch_id=None,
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
    canonical_config = (root / ".spec-harness/project.yaml").resolve()
    if Path(project_config).resolve() != canonical_config:
        raise ReviewPackageError("project_config must be .spec-harness/project.yaml")
    if not canonical_config.is_file():
        raise ReviewPackageError("project configuration path does not exist")
    _require_head_blob(root, canonical_config, "project configuration")
    (
        change_id,
        current_revisions,
        artifact_paths,
        artifact_hashes,
        design_risks,
        plan_batch_ids,
    ) = _artifact_state(
        root, design_path, plan_path, gate
    )
    if (
        not isinstance(risks, list)
        or not all(isinstance(risk, str) and risk.strip() for risk in risks)
        or sorted(set(risks)) != design_risks
    ):
        raise ReviewPackageError("risks must match design artifact")
    risks = design_risks
    if gate == "batch":
        if not isinstance(batch_id, str) or not re.fullmatch(r"B-[A-Z0-9-]+", batch_id):
            raise ReviewPackageError("batch gate requires batch_id")
        if batch_id not in plan_batch_ids:
            raise ReviewPackageError(f"batch_id {batch_id} is not declared in the Plan")
    elif batch_id is not None:
        raise ReviewPackageError("batch_id is valid only for the batch gate")
    if artifact_revisions is not None and artifact_revisions != current_revisions:
        raise ReviewPackageError("artifact_revisions must match current artifact files")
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
    change_root = (root / config["documents"]["changes_dir"] / change_id).resolve()
    expected_design = (change_root / config["change_packet"]["design_file"]).resolve()
    if Path(artifact_paths["design"]).resolve() != expected_design:
        raise ReviewPackageError("design artifact must use the configured Change Packet path")
    if gate in {"batch", "integration"}:
        expected_plan = (change_root / config["change_packet"]["plan_file"]).resolve()
        if Path(artifact_paths["plan"]).resolve() != expected_plan:
            raise ReviewPackageError("plan artifact must use the configured Change Packet path")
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
    if gate == "design" and not approvals.get("product"):
        raise ReviewPackageError("design gate requires product approval")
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
            evidence_path = _project_file(root, record["path"], f"evidence {name}")
            record["path"] = str(evidence_path)
            if record.get("exit_status") != 0:
                raise ReviewPackageError(f"evidence {name} exit_status must be 0")
            for field in ("timestamp", "command", "scope"):
                value = record.get(field)
                if not isinstance(value, str) or not value.strip():
                    raise ReviewPackageError(
                        f"evidence {name} {field} must be a non-empty string"
                    )
            try:
                datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00"))
            except ValueError as error:
                raise ReviewPackageError(f"evidence {name} timestamp must be ISO-8601") from error

    high_risk = HIGH_RISK_CATEGORIES | set(project_high_risk)
    required_human_risks = []
    for risk in risks:
        if gate == "integration" and risk in high_risk and not approvals.get("human"):
            raise ReviewPackageError(f"{risk} risk requires human approval")
        if gate == "integration" and risk in high_risk:
            required_human_risks.append(risk)

    normalized_approvals = {}
    if approvals.get("product"):
        normalized_approvals["product"] = _approval_record(
            root,
            approvals["product"],
            "product",
            "product-approver",
            change_id,
            {"design": current_revisions["design"]},
        )
    if approvals.get("human"):
        normalized_approvals["human"] = _approval_record(
            root,
            approvals["human"],
            "human",
            "human-approver",
            change_id,
            current_revisions,
            required_human_risks,
        )

    normalized_evidence = deepcopy(evidence)
    for name, record in normalized_evidence.items():
        if isinstance(record, dict) and record.get("path") and Path(record["path"]).is_file():
            record["sha256"] = hashlib.sha256(Path(record["path"]).read_bytes()).hexdigest()
    approval_hashes = {
        name: approval["sha256"] for name, approval in normalized_approvals.items()
    }

    return {
        "gate": gate,
        "batch_id": batch_id,
        "current_commit": current_commit,
        "implementer": implementer,
        "reviewer": reviewer,
        "risks": sorted(set(risks)),
        "approvals": normalized_approvals,
        "evidence": normalized_evidence,
        "required_checks": required_checks,
        "role_owners": role_owners,
        "artifact_revisions": current_revisions,
        "artifact_paths": artifact_paths,
        "artifact_hashes": artifact_hashes,
        "change_id": change_id,
        "approval_hashes": approval_hashes,
        "blocking_findings": blocking_findings,
        "project_high_risk": sorted(set(project_high_risk)),
        "project_config": str(Path(project_config).resolve()),
        "project_config_sha256": hashlib.sha256(canonical_config.read_bytes()).hexdigest(),
        "status": "gate_passed",
    }


def validate_review_package(package, project_root):
    if not isinstance(package, dict):
        raise ReviewPackageError("review package must be a mapping")
    try:
        artifact_paths = package["artifact_paths"]
        approvals = {
            name: approval["path"] for name, approval in package["approvals"].items()
        }
        rebuilt = build_review_package(
            gate=package["gate"],
            current_commit=package["current_commit"],
            implementer=package["implementer"],
            reviewer=package["reviewer"],
            evidence=deepcopy(package["evidence"]),
            risks=list(package["risks"]),
            approvals=approvals,
            project_root=project_root,
            project_config=package["project_config"],
            blocking_findings=list(package["blocking_findings"]),
            design_path=artifact_paths["design"],
            plan_path=artifact_paths.get("plan"),
            artifact_revisions=deepcopy(package["artifact_revisions"]),
            batch_id=package["batch_id"],
        )
    except (KeyError, TypeError, AttributeError, ReviewPackageError) as error:
        raise ReviewPackageError("review package does not match current project state") from error
    if package != rebuilt:
        raise ReviewPackageError("review package does not match current project state")
    return rebuilt


def _git_blob(root, commit, path, label):
    try:
        relative = path.resolve().relative_to(root).as_posix()
    except ValueError as error:
        raise ReviewPackageError(f"{label} path must be inside project root") from error
    result = subprocess.run(
        ["git", "-C", str(root), "show", f"{commit}:{relative}"],
        check=False,
        capture_output=True,
    )
    if result.returncode != 0:
        raise ReviewPackageError(f"{label} is missing from review commit")
    return result.stdout


def validate_review_package_snapshot(package, project_root):
    root = Path(project_root).resolve()
    expected_keys = {
        "gate",
        "batch_id",
        "current_commit",
        "implementer",
        "reviewer",
        "risks",
        "approvals",
        "evidence",
        "required_checks",
        "role_owners",
        "artifact_revisions",
        "artifact_paths",
        "artifact_hashes",
        "change_id",
        "approval_hashes",
        "blocking_findings",
        "project_high_risk",
        "project_config",
        "project_config_sha256",
        "status",
    }
    if not isinstance(package, dict) or set(package) != expected_keys:
        raise ReviewPackageError("review package does not match snapshot contract")
    for field in (
        "approvals",
        "evidence",
        "role_owners",
        "artifact_revisions",
        "artifact_paths",
        "artifact_hashes",
        "approval_hashes",
    ):
        if not isinstance(package[field], dict):
            raise ReviewPackageError(f"review package {field} must be a mapping")
    for field in ("risks", "required_checks", "blocking_findings", "project_high_risk"):
        if not isinstance(package[field], list):
            raise ReviewPackageError(f"review package {field} must be a list")
    commit = package["current_commit"]
    ancestor = subprocess.run(
        ["git", "-C", str(root), "merge-base", "--is-ancestor", str(commit), "HEAD"],
        check=False,
        capture_output=True,
    )
    if ancestor.returncode != 0:
        raise ReviewPackageError("review package commit is not reachable from HEAD")
    gate = package["gate"]
    if gate not in {"design", "batch", "integration"} or package["status"] != "gate_passed":
        raise ReviewPackageError("review package gate status is invalid")

    config_path = (root / ".spec-harness/project.yaml").resolve()
    if Path(package["project_config"]).resolve() != config_path:
        raise ReviewPackageError("review package project configuration is not canonical")
    config_blob = _git_blob(root, commit, config_path, "project configuration")
    if hashlib.sha256(config_blob).hexdigest() != package["project_config_sha256"]:
        raise ReviewPackageError("review package project configuration hash changed")
    try:
        config = yaml.safe_load(config_blob.decode("utf-8"))
    except (UnicodeDecodeError, yaml.YAMLError) as error:
        raise ReviewPackageError("review package project configuration is invalid") from error
    config_errors = validate_project_config(config, root)
    if config_errors:
        raise ReviewPackageError(f"project configuration: {config_errors[0]}")

    roles = {
        "design": config["review"]["design_gate"]["owner"],
        "batch": config["review"]["batch_gate"]["owner"],
        "integration": config["review"]["integration_gate"]["owner"],
    }
    required_checks = list(config["pre_merge"]["required"])
    project_high_risk = sorted(set(config["merge"]["require_human_approval"]))
    if (
        package["reviewer"] != roles[gate]
        or package["role_owners"] != roles
        or package["required_checks"] != required_checks
        or package["project_high_risk"] != project_high_risk
        or package["blocking_findings"] != []
    ):
        raise ReviewPackageError("review package policy fields changed")
    if gate in {"batch", "integration"} and package["implementer"] == package["reviewer"]:
        raise ReviewPackageError("review package violates reviewer separation")

    change_id = package["change_id"]
    change_root = (root / config["documents"]["changes_dir"] / change_id).resolve()
    expected_design = (change_root / config["change_packet"]["design_file"]).resolve()
    artifact_paths = package["artifact_paths"]
    if not isinstance(artifact_paths, dict) or Path(artifact_paths.get("design", "")).resolve() != expected_design:
        raise ReviewPackageError("review package Design path changed")
    design_blob = _git_blob(root, commit, expected_design, "design artifact")
    if hashlib.sha256(design_blob).hexdigest() != package["artifact_hashes"].get("design"):
        raise ReviewPackageError("review package Design hash changed")

    plan_blob = None
    expected_plan = None
    if gate in {"batch", "integration"}:
        expected_plan = (change_root / config["change_packet"]["plan_file"]).resolve()
        if Path(artifact_paths.get("plan", "")).resolve() != expected_plan:
            raise ReviewPackageError("review package Plan path changed")
        plan_blob = _git_blob(root, commit, expected_plan, "plan artifact")
        if hashlib.sha256(plan_blob).hexdigest() != package["artifact_hashes"].get("plan"):
            raise ReviewPackageError("review package Plan hash changed")

    with tempfile.TemporaryDirectory() as tempdir:
        temp = Path(tempdir)
        design_file = temp / "implement-design.md"
        design_file.write_bytes(design_blob)
        if validate_design(design_file):
            raise ReviewPackageError("review package Design is invalid")
        design_metadata, _, _ = parse_markdown_artifact(design_file)
        if gate in {"batch", "integration"}:
            plan_file = temp / "implement-plan.md"
            plan_file.write_bytes(plan_blob)
            if validate_plan(plan_file, design_file):
                raise ReviewPackageError("review package Plan is invalid")
            plan_metadata, plan_body, _ = parse_markdown_artifact(plan_file)
        else:
            plan_metadata = None
            plan_body = ""

    revisions = {"design": design_metadata.get("revision")}
    if plan_metadata is not None:
        revisions["plan"] = plan_metadata.get("revision")
    risks = design_metadata.get("risks") or []
    if (
        design_metadata.get("change_id") != change_id
        or package["artifact_revisions"] != revisions
        or package["risks"] != sorted(set(risks))
    ):
        raise ReviewPackageError("review package artifact metadata changed")

    batch_id = package["batch_id"]
    if gate == "batch":
        batch_ids = set(
            re.findall(r"^## Batch (B-[A-Z0-9-]+)\s*$", plan_body, re.MULTILINE)
        )
        if batch_id not in batch_ids:
            raise ReviewPackageError("review package Batch is not declared in the Plan")
    elif batch_id is not None:
        raise ReviewPackageError("review package has unexpected batch_id")

    evidence = package["evidence"]
    if gate in {"batch", "integration"}:
        if not isinstance(evidence, dict) or set(evidence) != set(required_checks):
            raise ReviewPackageError("review package required evidence changed")
        for name, record in evidence.items():
            if not isinstance(record, dict) or record.get("commit") != commit:
                raise ReviewPackageError(f"review package evidence {name} commit changed")
            path = _project_file(root, record.get("path"), f"evidence {name}")
            if hashlib.sha256(path.read_bytes()).hexdigest() != record.get("sha256"):
                raise ReviewPackageError(f"review package evidence {name} hash changed")
            if record.get("exit_status") != 0:
                raise ReviewPackageError(f"review package evidence {name} failed")
            for field in ("timestamp", "command", "scope"):
                value = record.get(field)
                if not isinstance(value, str) or not value.strip():
                    raise ReviewPackageError(
                        f"review package evidence {name} {field} changed"
                    )
            try:
                datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00"))
            except ValueError as error:
                raise ReviewPackageError(
                    f"review package evidence {name} timestamp changed"
                ) from error
    elif evidence != {}:
        raise ReviewPackageError("Design review package must not contain command evidence")

    approvals = package["approvals"]
    normalized_approvals = {}
    if "product" in approvals:
        normalized_approvals["product"] = _approval_record(
            root,
            approvals["product"]["path"],
            "product",
            "product-approver",
            change_id,
            {"design": revisions["design"]},
        )
    high_risk = sorted(set(risks) & set(project_high_risk))
    if "human" in approvals:
        normalized_approvals["human"] = _approval_record(
            root,
            approvals["human"]["path"],
            "human",
            "human-approver",
            change_id,
            revisions,
            high_risk,
        )
    if gate == "design" and "product" not in normalized_approvals:
        raise ReviewPackageError("Design review package lacks product approval")
    if gate == "integration" and high_risk and "human" not in normalized_approvals:
        raise ReviewPackageError("Integration review package lacks human approval")
    if approvals != normalized_approvals:
        raise ReviewPackageError("review package approval records changed")
    approval_hashes = {
        name: approval["sha256"] for name, approval in normalized_approvals.items()
    }
    if package["approval_hashes"] != approval_hashes:
        raise ReviewPackageError("review package approval hashes changed")
    return package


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
