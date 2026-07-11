#!/usr/bin/env python3
import argparse
from datetime import datetime, timezone
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import deep_merge, load_yaml, parse_markdown_artifact
from build_review_package import ReviewPackageError, validate_review_package
from validate_config import validate_project_config
from validate_design import validate_design
from validate_plan import validate_plan


CHANGE_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*$")
ACTOR_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._@/-]*$")
ALLOWED_TRANSITIONS = {
    "UNINITIALIZED": {"PROJECT_READY"},
    "PROJECT_BLOCKED": {"PROJECT_READY"},
    "PROJECT_READY": {"DESIGN_DRAFT"},
    "DESIGN_BLOCKED": {"DESIGN_DRAFT"},
    "DESIGN_DRAFT": {"DESIGN_FROZEN"},
    "DESIGN_FROZEN": {"PLAN_READY"},
    "PLAN_BLOCKED": {"PLAN_READY"},
    "BATCH_BLOCKED": {"PLAN_READY"},
    "PLAN_READY": {"BATCHES_RUNNING"},
    "BATCHES_RUNNING": {"BATCHES_REVIEWED"},
    "INTEGRATION_BLOCKED": {"BATCHES_REVIEWED"},
    "BATCHES_REVIEWED": {"INTEGRATION_VERIFIED"},
    "INTEGRATION_VERIFIED": {"MERGED"},
}
GATED_TARGETS = {
    "DESIGN_FROZEN": "design_gate",
    "BATCHES_REVIEWED": "batch_gate",
    "INTEGRATION_VERIFIED": "integration_gate",
    "MERGED": "integration_gate",
}
EVIDENCE_GATES = {
    "DESIGN_FROZEN": "design",
    "BATCHES_REVIEWED": "batch",
    "INTEGRATION_VERIFIED": "integration",
}


class RoutePhaseError(ValueError):
    pass


def _validate_change_id(change_id):
    if not isinstance(change_id, str) or not CHANGE_ID_PATTERN.fullmatch(change_id):
        raise RoutePhaseError("change_id must be a safe slug")


def _head_commit(root):
    result = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RoutePhaseError("project root must be a Git repository with a commit")
    return result.stdout.strip()


def _last_transition_state(root, path):
    if not path.is_file():
        return None
    last_state = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("transition "):
            continue
        try:
            record = json.loads(line.removeprefix("transition "))
        except json.JSONDecodeError:
            continue
        if not isinstance(record, dict) or not isinstance(record.get("target_state"), str):
            continue
        evidence = record.get("evidence")
        if not _commit_exists(root, record.get("commit")) or not isinstance(evidence, list):
            continue
        valid_evidence = True
        for item in evidence:
            if not isinstance(item, dict):
                valid_evidence = False
                break
            evidence_path = (root / str(item.get("path", ""))).resolve()
            try:
                evidence_path.relative_to(root)
            except ValueError:
                valid_evidence = False
                break
            if (
                not evidence_path.is_file()
                or hashlib.sha256(evidence_path.read_bytes()).hexdigest() != item.get("sha256")
            ):
                valid_evidence = False
                break
        if valid_evidence and record.get("target_state") in EVIDENCE_GATES:
            valid_evidence = _ledger_gate_evidence_matches(
                root,
                path.parent.name,
                record,
                [
                    (root / str(item["path"])).resolve()
                    for item in evidence
                    if isinstance(item, dict) and item.get("path")
                ],
            )
        if valid_evidence:
            last_state = record["target_state"]
    return last_state


def _effective_config(root):
    config_path = root / ".spec-harness/project.yaml"
    if not config_path.is_file():
        raise RoutePhaseError("project configuration is required for gated transitions")
    base_config = load_yaml(config_path)
    local_path = root / ".spec-harness/local.yaml"
    if local_path.is_file():
        local_config = load_yaml(local_path)
        errors = validate_project_config(local_config, root, base_config=base_config)
        config = deep_merge(base_config, local_config)
    else:
        config = base_config
        errors = validate_project_config(config, root)
    if errors:
        raise RoutePhaseError(f"project configuration: {errors[0]}")
    return config


def _gate_owner(root, target_state):
    gate = GATED_TARGETS.get(target_state)
    if gate is None:
        return None
    config = _effective_config(root)
    return config["review"][gate]["owner"]


def _materialized_artifacts(root, change_id, target_state):
    if target_state == "PROJECT_READY":
        _effective_config(root)
        return {}, {}
    config = _effective_config(root)
    documents = config["documents"]
    packet = config["change_packet"]
    change_root = root / documents["changes_dir"] / change_id
    design_path = change_root / packet["design_file"]
    if target_state == "DESIGN_DRAFT":
        expected_design_status = "draft"
    else:
        expected_design_status = "frozen"
    try:
        design, _, _ = parse_markdown_artifact(design_path)
    except (OSError, ValueError) as error:
        raise RoutePhaseError(f"target state {target_state} is not materialized") from error
    if design.get("status") != expected_design_status or validate_design(
        design_path, project_root=root
    ):
        raise RoutePhaseError(f"target state {target_state} is not materialized")
    revisions = {"design": design.get("revision")}
    hashes = {"design": hashlib.sha256(design_path.read_bytes()).hexdigest()}
    if target_state in {"DESIGN_DRAFT", "DESIGN_FROZEN"}:
        return revisions, hashes

    plan_path = change_root / packet["plan_file"]
    expected_plan_status = {
        "PLAN_READY": "planned",
        "BATCHES_RUNNING": "in_progress",
        "BATCHES_REVIEWED": "verified",
        "INTEGRATION_VERIFIED": "verified",
        "MERGED": "merged",
    }.get(target_state)
    if expected_plan_status is None:
        raise RoutePhaseError(f"target state {target_state} is not materialized")
    try:
        plan, _, _ = parse_markdown_artifact(plan_path)
    except (OSError, ValueError) as error:
        raise RoutePhaseError(f"target state {target_state} is not materialized") from error
    if plan.get("status") != expected_plan_status or validate_plan(plan_path, design_path):
        raise RoutePhaseError(f"target state {target_state} is not materialized")
    revisions["plan"] = plan.get("revision")
    hashes["plan"] = hashlib.sha256(plan_path.read_bytes()).hexdigest()
    return revisions, hashes


def _gate_evidence_matches(paths, gate, change_id, head, revisions, hashes, root):
    for path in paths:
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        try:
            validate_review_package(record, root)
        except ReviewPackageError:
            continue
        if (
            record.get("gate") == gate
            and record.get("status") == "gate_passed"
            and record.get("change_id") == change_id
            and record.get("current_commit") == head
            and record.get("artifact_revisions") == revisions
            and record.get("artifact_hashes") == hashes
        ):
            return True
    return False


def _package_files_match(root, records):
    if not isinstance(records, dict):
        return False
    for record in records.values():
        if not isinstance(record, dict):
            return False
        path = Path(str(record.get("path", ""))).resolve()
        try:
            path.relative_to(root)
        except ValueError:
            return False
        if (
            not path.is_file()
            or hashlib.sha256(path.read_bytes()).hexdigest() != record.get("sha256")
        ):
            return False
    return True


def _ledger_gate_evidence_matches(root, change_id, transition, paths):
    target_state = transition.get("target_state")
    gate = EVIDENCE_GATES.get(target_state)
    if gate is None:
        return True
    try:
        config = _effective_config(root)
        revisions, hashes = _materialized_artifacts(root, change_id, target_state)
    except (OSError, ValueError, RoutePhaseError):
        return False
    expected_owner = config["review"][GATED_TARGETS[target_state]]["owner"]
    roles = {
        "design": config["review"]["design_gate"]["owner"],
        "batch": config["review"]["batch_gate"]["owner"],
        "integration": config["review"]["integration_gate"]["owner"],
    }
    config_path = (root / ".spec-harness/project.yaml").resolve()
    config_hash = hashlib.sha256(config_path.read_bytes()).hexdigest()
    for path in paths:
        try:
            package = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(package, dict):
            continue
        approvals = package.get("approvals")
        package_evidence = package.get("evidence")
        if (
            package.get("gate") != gate
            or package.get("status") != "gate_passed"
            or package.get("change_id") != change_id
            or package.get("current_commit") != transition.get("commit")
            or package.get("artifact_revisions") != revisions
            or package.get("artifact_hashes") != hashes
            or transition.get("artifact_revision")
            != revisions.get("plan", revisions.get("design"))
            or transition.get("artifact_hashes") != hashes
            or transition.get("actor") != expected_owner
            or package.get("reviewer") != expected_owner
            or package.get("role_owners") != roles
            or package.get("required_checks") != list(config["pre_merge"]["required"])
            or package.get("project_high_risk")
            != sorted(set(config["merge"]["require_human_approval"]))
            or Path(str(package.get("project_config", ""))).resolve() != config_path
            or package.get("project_config_sha256") != config_hash
            or package.get("blocking_findings") != []
            or not _package_files_match(root, approvals)
            or not _package_files_match(root, package_evidence)
        ):
            continue
        if gate == "design" and "product" not in approvals:
            continue
        if gate in {"batch", "integration"}:
            if package.get("implementer") == package.get("reviewer"):
                continue
            if set(package_evidence) != set(config["pre_merge"]["required"]):
                continue
        high_risk = set(package.get("risks") or []) & set(
            config["merge"]["require_human_approval"]
        )
        if gate == "integration" and high_risk and "human" not in approvals:
            continue
        return True
    return False


def _result(task_type, root, change_id, current_state, target_state, **extra):
    result = {
        "task_type": task_type,
        "project_root": str(root),
        "change_id": change_id,
        "current_state": current_state,
        "target_state": target_state,
        "risk": extra.pop("risk", []),
        "required_gates": extra.pop("required_gates", []),
    }
    result.update(extra)
    return result


def _commit_exists(root, commit):
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{7,64}", commit):
        return False
    result = subprocess.run(
        ["git", "-C", str(root), "merge-base", "--is-ancestor", commit, "HEAD"],
        check=False,
        capture_output=True,
    )
    return result.returncode == 0


def _completed_batches(root, progress_path):
    if not progress_path.is_file():
        return []
    completed = []
    change_id = progress_path.parent.name
    for line in progress_path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("batch-complete "):
            continue
        try:
            record = json.loads(line.removeprefix("batch-complete "))
        except json.JSONDecodeError:
            continue
        if not isinstance(record, dict):
            continue
        batch_id = record.get("batch_id")
        commit = record.get("commit")
        review = record.get("review_package")
        if (
            not isinstance(batch_id, str)
            or not re.fullmatch(r"B-[A-Z0-9-]+", batch_id)
            or not _commit_exists(root, commit)
            or not isinstance(review, dict)
        ):
            continue
        review_path = (root / str(review.get("path", ""))).resolve()
        try:
            review_path.relative_to(root)
        except ValueError:
            continue
        if (
            not review_path.is_file()
            or hashlib.sha256(review_path.read_bytes()).hexdigest() != review.get("sha256")
        ):
            continue
        try:
            package = json.loads(review_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        config = _effective_config(root)
        expected_owner = config["review"]["batch_gate"]["owner"]
        if (
            not isinstance(package, dict)
            or package.get("gate") != "batch"
            or package.get("status") != "gate_passed"
            or package.get("change_id") != change_id
            or package.get("current_commit") != commit
            or package.get("reviewer") != expected_owner
            or package.get("implementer") == expected_owner
            or package.get("blocking_findings") != []
            or package.get("required_checks") != list(config["pre_merge"]["required"])
            or set(package.get("evidence") or {}) != set(config["pre_merge"]["required"])
            or not _package_files_match(root, package.get("evidence"))
        ):
            continue
        completed.append(batch_id)
    return completed


def record_batch_completion(project_root, change_id, batch_id, review_package):
    root = Path(project_root).resolve()
    _validate_change_id(change_id)
    if not isinstance(batch_id, str) or not re.fullmatch(r"B-[A-Z0-9-]+", batch_id):
        raise RoutePhaseError("batch_id must match B-[A-Z0-9-]+")
    package_path = Path(review_package)
    package_path = (
        package_path.resolve()
        if package_path.is_absolute()
        else (root / package_path).resolve()
    )
    try:
        relative = package_path.relative_to(root)
    except ValueError as error:
        raise RoutePhaseError("review package must be inside project root") from error
    if not package_path.is_file():
        raise RoutePhaseError("review package path does not exist")
    try:
        package = json.loads(package_path.read_text(encoding="utf-8"))
        validate_review_package(package, root)
    except (OSError, json.JSONDecodeError, ReviewPackageError) as error:
        raise RoutePhaseError("batch review package is invalid") from error
    head = _head_commit(root)
    if (
        package.get("gate") != "batch"
        or package.get("change_id") != change_id
        or package.get("current_commit") != head
    ):
        raise RoutePhaseError("batch review package does not match current Batch")
    path = root / ".spec-harness/runs" / change_id / "progress.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "batch_id": batch_id,
        "commit": head,
        "review_package": {
            "path": str(relative),
            "sha256": hashlib.sha256(package_path.read_bytes()).hexdigest(),
        },
    }
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"batch-complete {json.dumps(record, sort_keys=True)}\n")
    return path


def record_transition(
    project_root,
    change_id,
    result,
    *,
    actor,
    artifact_revision=None,
    evidence_paths=None,
):
    root = Path(project_root).resolve()
    _validate_change_id(change_id)
    if not isinstance(result, dict):
        raise RoutePhaseError("transition result must be a mapping")
    current_state = result.get("current_state")
    target_state = result.get("target_state")
    if target_state not in ALLOWED_TRANSITIONS.get(current_state, set()):
        raise RoutePhaseError(f"illegal state transition {current_state} -> {target_state}")
    if not isinstance(actor, str) or not ACTOR_PATTERN.fullmatch(actor):
        raise RoutePhaseError("actor contains invalid characters")
    expected_actor = _gate_owner(root, target_state)
    if expected_actor is not None and actor != expected_actor:
        raise RoutePhaseError(
            f"{target_state} transition actor must be {expected_actor}"
        )
    if (
        not isinstance(artifact_revision, int)
        or isinstance(artifact_revision, bool)
        or artifact_revision < 1
    ):
        raise RoutePhaseError("artifact_revision must be a positive integer")
    if not evidence_paths:
        raise RoutePhaseError("evidence is required")
    path = root / ".spec-harness/runs" / change_id / "progress.md"
    ledger_state = _last_transition_state(root, path)
    if ledger_state is not None and ledger_state != current_state:
        raise RoutePhaseError(
            f"ledger current state is {ledger_state}, got {current_state}"
        )
    revisions, artifact_hashes = _materialized_artifacts(root, change_id, target_state)
    expected_revision = revisions.get("plan", revisions.get("design"))
    if expected_revision is not None and artifact_revision != expected_revision:
        raise RoutePhaseError(
            f"artifact_revision must match current artifact revision {expected_revision}"
        )
    normalized_evidence = []
    resolved_evidence = []
    for evidence_path in evidence_paths:
        if not isinstance(evidence_path, str) or "\n" in evidence_path or "\r" in evidence_path:
            raise RoutePhaseError("evidence path contains invalid characters")
        candidate = Path(evidence_path)
        resolved = candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()
        try:
            relative = resolved.relative_to(root)
        except ValueError as error:
            raise RoutePhaseError("evidence path must be inside project root") from error
        if not resolved.is_file():
            raise RoutePhaseError(f"evidence path does not exist: {evidence_path}")
        resolved_evidence.append(resolved)
        normalized_evidence.append(
            {
                "path": str(relative),
                "sha256": hashlib.sha256(resolved.read_bytes()).hexdigest(),
            }
        )
    head = _head_commit(root)
    evidence_gate = EVIDENCE_GATES.get(target_state)
    if evidence_gate and not _gate_evidence_matches(
        resolved_evidence,
        evidence_gate,
        change_id,
        head,
        revisions,
        artifact_hashes,
        root,
    ):
        raise RoutePhaseError(
            f"{evidence_gate} gate evidence does not match current transition"
        )
    task_type = result.get("task_type")
    if not isinstance(task_type, str) or not task_type or "\n" in task_type or "\r" in task_type:
        raise RoutePhaseError("task_type must be a safe non-empty string")
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "current_state": current_state,
        "target_state": target_state,
        "task_type": task_type,
        "actor": actor,
        "artifact_revision": artifact_revision,
        "artifact_hashes": artifact_hashes,
        "commit": head,
        "evidence": normalized_evidence,
    }
    line = f"transition {json.dumps(record, sort_keys=True)}\n"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line)
    return path


def route_phase(project_root, change_id):
    root = Path(project_root).resolve()
    _validate_change_id(change_id)
    config_path = root / ".spec-harness/project.yaml"
    if not config_path.is_file():
        return _result("init", root, change_id, "UNINITIALIZED", "PROJECT_READY")

    base_config = load_yaml(config_path)
    local_path = root / ".spec-harness/local.yaml"
    if local_path.is_file():
        local_config = load_yaml(local_path)
        config_errors = validate_project_config(local_config, root, base_config=base_config)
        config = deep_merge(base_config, local_config)
    else:
        config = base_config
        config_errors = validate_project_config(config, root)
    if config_errors:
        return _result(
            "init",
            root,
            change_id,
            "PROJECT_BLOCKED",
            "PROJECT_READY",
            required_gates=["tech-lead-confirmation"],
            errors=config_errors,
        )
    documents = config.get("documents") or {}
    packet = config.get("change_packet") or {}
    change_dir = root / documents.get("changes_dir", "docs/changes") / change_id
    design_path = change_dir / packet.get("design_file", "implement-design.md")
    plan_path = change_dir / packet.get("plan_file", "implement-plan.md")
    progress_path = root / ".spec-harness/runs" / change_id / "progress.md"

    if not design_path.is_file():
        return _result(
            "design",
            root,
            change_id,
            "PROJECT_READY",
            "DESIGN_DRAFT",
            required_gates=["design"],
        )

    design_metadata, _, _ = parse_markdown_artifact(design_path)
    risk = design_metadata.get("risks") or []
    design_errors = validate_design(design_path, project_root=root)
    if design_errors:
        return _result(
            "design",
            root,
            change_id,
            "DESIGN_BLOCKED",
            "DESIGN_DRAFT",
            risk=risk,
            required_gates=["design"],
            errors=design_errors,
        )
    if design_metadata.get("status") != "frozen":
        return _result(
            "design",
            root,
            change_id,
            "DESIGN_DRAFT",
            "DESIGN_FROZEN",
            risk=risk,
            required_gates=["design"],
        )
    ledger_state = _last_transition_state(root, progress_path)
    lifecycle_order = {
        "DESIGN_FROZEN": 1,
        "PLAN_READY": 2,
        "BATCHES_RUNNING": 3,
        "BATCHES_REVIEWED": 4,
        "INTEGRATION_VERIFIED": 5,
        "MERGED": 6,
    }
    if lifecycle_order.get(ledger_state, 0) < lifecycle_order["DESIGN_FROZEN"]:
        return _result(
            "review",
            root,
            change_id,
            "DESIGN_DRAFT",
            "DESIGN_FROZEN",
            risk=risk,
            required_gates=["design"],
        )
    if not plan_path.is_file():
        return _result("plan", root, change_id, "DESIGN_FROZEN", "PLAN_READY", risk=risk)

    plan_metadata, _, _ = parse_markdown_artifact(plan_path)
    plan_errors = validate_plan(plan_path, design_path)
    if plan_errors:
        return _result(
            "plan",
            root,
            change_id,
            "PLAN_BLOCKED",
            "PLAN_READY",
            risk=risk,
            errors=plan_errors,
        )
    status = plan_metadata.get("status")
    if status == "merged":
        return _result("audit", root, change_id, "MERGED", "MERGED", risk=risk)
    if status == "verified":
        gates = ["integration"]
        high_risk = set(config.get("merge", {}).get("require_human_approval", []))
        if high_risk & set(risk):
            gates.append("human-approval")
        return _result(
            "review",
            root,
            change_id,
            "BATCHES_REVIEWED",
            "INTEGRATION_VERIFIED",
            risk=risk,
            required_gates=gates,
        )
    if status == "blocked":
        blocked_state = plan_metadata.get("blocked_state") or "BATCH_BLOCKED"
        return _result(
            "review",
            root,
            change_id,
            blocked_state,
            "PLAN_READY",
            risk=risk,
            required_gates=["tech-lead"],
        )
    completed = _completed_batches(root, progress_path)
    if completed:
        return _result(
            "resume",
            root,
            change_id,
            "BATCHES_RUNNING",
            "BATCHES_REVIEWED",
            risk=risk,
            required_gates=["batch"],
            completed_batches=completed,
        )
    if status in {"planned", "in_progress"}:
        current_state = "PLAN_READY" if status == "planned" else "BATCHES_RUNNING"
        target_state = "BATCHES_RUNNING" if status == "planned" else "BATCHES_REVIEWED"
        return _result(
            "execute",
            root,
            change_id,
            current_state,
            target_state,
            risk=risk,
            required_gates=["batch"],
            completed_batches=[],
        )
    return _result("plan", root, change_id, "DESIGN_FROZEN", "PLAN_READY", risk=risk)


def main():
    parser = argparse.ArgumentParser(description="Route an Ink-Harness change to its next phase.")
    parser.add_argument("--project-root", required=True)
    parser.add_argument("--change-id", required=True)
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--record-batch", action="store_true")
    parser.add_argument("--batch-id")
    parser.add_argument("--review-package")
    parser.add_argument("--from-state")
    parser.add_argument("--to-state")
    parser.add_argument("--task-type")
    parser.add_argument("--actor")
    parser.add_argument("--artifact-revision", type=int)
    parser.add_argument("--evidence", action="append", default=[])
    args = parser.parse_args()
    try:
        if args.record and args.record_batch:
            parser.error("--record and --record-batch are mutually exclusive")
        if args.record_batch:
            if not args.batch_id or not args.review_package:
                parser.error("--record-batch requires --batch-id and --review-package")
            record_batch_completion(
                args.project_root,
                args.change_id,
                args.batch_id,
                args.review_package,
            )
            result = {
                "change_id": args.change_id,
                "recorded_batch": args.batch_id,
                "review_package": str(Path(args.review_package).resolve()),
            }
        elif args.record:
            required = {
                "--from-state": args.from_state,
                "--to-state": args.to_state,
                "--task-type": args.task_type,
                "--actor": args.actor,
                "--artifact-revision": args.artifact_revision,
            }
            missing = [name for name, value in required.items() if value is None]
            if missing:
                parser.error(f"--record requires {', '.join(missing)}")
            result = {
                "current_state": args.from_state,
                "target_state": args.to_state,
                "task_type": args.task_type,
            }
            record_transition(
                args.project_root,
                args.change_id,
                result,
                actor=args.actor,
                artifact_revision=args.artifact_revision,
                evidence_paths=args.evidence,
            )
        else:
            result = route_phase(args.project_root, args.change_id)
    except (OSError, ValueError, RoutePhaseError) as error:
        print(f"phase router: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
