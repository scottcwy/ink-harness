#!/usr/bin/env python3
import argparse
import json
import re
import sys
from pathlib import Path

import yaml


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import parse_markdown_artifact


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


def _completed_batches(progress_path):
    if not progress_path.is_file():
        return []
    return re.findall(r"(?:Task|Batch) (B-[A-Z0-9-]+): complete\b", progress_path.read_text(encoding="utf-8"))


def route_phase(project_root, change_id):
    root = Path(project_root).resolve()
    config_path = root / ".spec-harness/project.yaml"
    if not config_path.is_file():
        return _result("init", root, change_id, "UNINITIALIZED", "PROJECT_READY")

    config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    documents = config.get("documents") or {}
    packet = config.get("change_packet") or {}
    change_dir = root / documents.get("changes_dir", "docs/changes") / change_id
    design_path = change_dir / packet.get("design_file", "implement-design.md")
    plan_path = change_dir / packet.get("plan_file", "implement-plan.md")
    progress_path = root / ".spec-harness/runs" / change_id / "progress.md"

    completed = _completed_batches(progress_path)
    if completed:
        return _result(
            "resume",
            root,
            change_id,
            "BATCHES_RUNNING",
            "BATCHES_REVIEWED",
            completed_batches=completed,
        )
    if not design_path.is_file():
        return _result("design", root, change_id, "PROJECT_READY", "DESIGN_DRAFT")

    design_metadata, _, _ = parse_markdown_artifact(design_path)
    risk = design_metadata.get("risks") or []
    if design_metadata.get("status") != "frozen":
        return _result("design", root, change_id, "DESIGN_DRAFT", "DESIGN_FROZEN", risk=risk)
    if not plan_path.is_file():
        return _result("plan", root, change_id, "DESIGN_FROZEN", "PLAN_READY", risk=risk)

    plan_metadata, _, _ = parse_markdown_artifact(plan_path)
    status = plan_metadata.get("status")
    if status in {"planned", "in_progress", "blocked"}:
        return _result("execute", root, change_id, "PLAN_READY", "BATCHES_REVIEWED", risk=risk)
    if status == "verified":
        return _result("review", root, change_id, "BATCHES_REVIEWED", "INTEGRATION_VERIFIED", risk=risk)
    if status == "merged":
        return _result("audit", root, change_id, "MERGED", "MERGED", risk=risk)
    return _result("plan", root, change_id, "DESIGN_FROZEN", "PLAN_READY", risk=risk)


def main():
    parser = argparse.ArgumentParser(description="Route an Ink-Harness change to its next phase.")
    parser.add_argument("--project-root", required=True)
    parser.add_argument("--change-id", required=True)
    args = parser.parse_args()
    print(json.dumps(route_phase(args.project_root, args.change_id), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
