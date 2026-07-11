#!/usr/bin/env python3
import argparse
from datetime import datetime, timezone
import json
import re
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import deep_merge, load_yaml, parse_markdown_artifact
from validate_config import validate_project_config
from validate_design import validate_design
from validate_plan import validate_plan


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
    result = subprocess.run(
        ["git", "-C", str(root), "cat-file", "-e", f"{commit}^{{commit}}"],
        check=False,
        capture_output=True,
    )
    return result.returncode == 0


def _completed_batches(root, progress_path):
    if not progress_path.is_file():
        return []
    completed = []
    pattern = re.compile(
        r"(?:Task|Batch) (B-[A-Z0-9-]+): complete \(commit ([0-9a-f]+), review clean\)"
    )
    for batch_id, commit in pattern.findall(progress_path.read_text(encoding="utf-8")):
        if _commit_exists(root, commit):
            completed.append(batch_id)
    return completed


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
    path = root / ".spec-harness/runs" / change_id / "progress.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).isoformat()
    evidence = ",".join(evidence_paths or []) or "none"
    revision = artifact_revision if artifact_revision is not None else "none"
    line = (
        f"{timestamp} {result['current_state']} -> {result['target_state']} "
        f"task={result['task_type']} actor={actor} revision={revision} evidence={evidence}\n"
    )
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line)
    return path


def route_phase(project_root, change_id):
    root = Path(project_root).resolve()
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
        return _result(
            "execute",
            root,
            change_id,
            "PLAN_READY" if status == "planned" else "BATCHES_RUNNING",
            "BATCHES_REVIEWED",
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
    parser.add_argument("--actor")
    parser.add_argument("--artifact-revision", type=int)
    parser.add_argument("--evidence", action="append", default=[])
    args = parser.parse_args()
    result = route_phase(args.project_root, args.change_id)
    if args.record:
        if not args.actor:
            parser.error("--record requires --actor")
        record_transition(
            args.project_root,
            args.change_id,
            result,
            actor=args.actor,
            artifact_revision=args.artifact_revision,
            evidence_paths=args.evidence,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
