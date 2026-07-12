#!/usr/bin/env python3
import argparse
import hashlib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import load_yaml, parse_markdown_artifact, resolve_project_path, section_text
from validate_config import validate_project_config
from validate_design import validate_design
from validate_plan import validate_plan
from route_phase import route_phase


class MinipowersAdapterError(ValueError):
    pass


def _git(root, *args):
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise MinipowersAdapterError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout.strip()


def _safe_change_id(change_id):
    if not isinstance(change_id, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", change_id):
        raise MinipowersAdapterError("change_id must be a safe slug")


def _safe_batch_id(batch_id):
    if not isinstance(batch_id, str) or not re.fullmatch(r"B-[A-Z0-9-]+", batch_id):
        raise MinipowersAdapterError("batch_id must match B-[A-Z0-9-]+")


def _head_bytes(root, path, label):
    try:
        relative = path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError as error:
        raise MinipowersAdapterError(f"{label} must be inside project root") from error
    result = subprocess.run(
        ["git", "-C", str(root), "show", f"HEAD:{relative}"],
        check=False,
        capture_output=True,
    )
    if result.returncode != 0:
        raise MinipowersAdapterError(f"{label} must exist in repository HEAD")
    current = path.read_bytes()
    if current != result.stdout:
        raise MinipowersAdapterError(f"{label} must match repository HEAD")
    return current


def _batch_section(plan_body, batch_id):
    matches = list(re.finditer(r"^## Batch (B-[A-Z0-9-]+)\s*$", plan_body, re.MULTILINE))
    for index, match in enumerate(matches):
        if match.group(1) != batch_id:
            continue
        end = matches[index + 1].start() if index + 1 < len(matches) else len(plan_body)
        section = plan_body[match.start():end]
        final_gate = section.find("\n## Final Integration Gate")
        return section[:final_gate] if final_gate >= 0 else section
    raise MinipowersAdapterError(f"Batch {batch_id} is not declared in the Plan")


def _criterion_text(design_body, batch_body):
    batch_ids = sorted(set(re.findall(r"\bAC-[A-Z0-9-]+\b", batch_body)))
    acceptance = section_text(design_body, "Acceptance Criteria")
    lines = []
    for line in acceptance.splitlines():
        if any(re.search(rf"\b{re.escape(criterion)}\b", line) for criterion in batch_ids):
            lines.append(line)
    return "\n".join(lines) or "No matching Acceptance Criteria text found."


def _project_output(root, output, change_id, batch_id):
    batch_root = (
        root / ".spec-harness" / "runs" / change_id / "batches" / batch_id
    ).resolve()
    default = batch_root / "task-brief.md"
    candidate = Path(output) if output else default
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError as error:
        raise MinipowersAdapterError("output must be inside project root") from error
    try:
        resolved.relative_to(batch_root)
    except ValueError as error:
        raise MinipowersAdapterError(
            "output must stay inside Batch run directory"
        ) from error
    return resolved


def build_task_brief(project_root, change_id, batch_id, output=None):
    root = Path(project_root).resolve()
    _safe_change_id(change_id)
    _safe_batch_id(batch_id)
    config_path = root / ".spec-harness" / "project.yaml"
    if not config_path.is_file():
        raise MinipowersAdapterError("canonical .spec-harness/project.yaml is required")
    config = load_yaml(config_path)
    config_errors = validate_project_config(config, root)
    if config_errors:
        raise MinipowersAdapterError("invalid project adapter: " + "; ".join(config_errors))
    config_bytes = _head_bytes(root, config_path, "project config")

    changes_dir = resolve_project_path(root, config["documents"]["changes_dir"])
    change_root = changes_dir / change_id
    design_path = change_root / config["change_packet"]["design_file"]
    plan_path = change_root / config["change_packet"]["plan_file"]
    design_errors = validate_design(design_path, project_root=root)
    plan_errors = validate_plan(plan_path, design_path)
    errors = sorted(set(design_errors + plan_errors))
    if errors:
        raise MinipowersAdapterError("; ".join(errors))

    design_bytes = _head_bytes(root, design_path, "design artifact")
    plan_bytes = _head_bytes(root, plan_path, "plan artifact")
    lifecycle = route_phase(root, change_id)
    if lifecycle.get("task_type") not in {"execute", "resume"}:
        raise MinipowersAdapterError(
            "lifecycle is not ready for execution: "
            f"{lifecycle.get('current_state')} -> {lifecycle.get('target_state')}"
        )
    if batch_id in lifecycle.get("completed_batches", []):
        raise MinipowersAdapterError(f"Batch {batch_id} is already complete")
    design_metadata, design_body, _ = parse_markdown_artifact(design_path)
    plan_metadata, plan_body, _ = parse_markdown_artifact(plan_path)
    batch_body = _batch_section(plan_body, batch_id).strip()
    source_commit = _git(root, "rev-parse", "HEAD")
    destination = _project_output(root, output, change_id, batch_id)
    evidence_dir = destination.parent / "evidence"

    content = f"""---
change_id: {change_id}
batch_id: {batch_id}
source_commit: {source_commit}
design_revision: {design_metadata['revision']}
plan_revision: {plan_metadata['revision']}
design_sha256: {hashlib.sha256(design_bytes).hexdigest()}
plan_sha256: {hashlib.sha256(plan_bytes).hexdigest()}
project_config_sha256: {hashlib.sha256(config_bytes).hexdigest()}
---

# {batch_id} Minipowers Implementation Task

## Source Contract

- Frozen Design: `{design_path.relative_to(root).as_posix()}` revision {design_metadata['revision']}
- Implementation Plan: `{plan_path.relative_to(root).as_posix()}` revision {plan_metadata['revision']}
- Evidence directory: `{evidence_dir.relative_to(root).as_posix()}`

Read the frozen Design and this complete brief before editing. Exact values in the Batch section are requirements.

## Acceptance Criteria Text

{_criterion_text(design_body, batch_body)}

## Batch Contract

{batch_body}

## Minipowers Method Contract

- Use Minipowers test-driven-development for behavior changes and preserve RED and GREEN command output.
- Use systematic-debugging for failures and verification-before-completion before reporting done.
- Commit coherent, revertible steps on this Batch branch.
- Report `DONE`, `DONE_WITH_CONCERNS`, `NEEDS_CONTEXT`, `DESIGN_BLOCKED`, or `BATCH_BLOCKED` with commit SHAs, files, commands, raw evidence paths, and concerns.
- Do not dispatch another Implementation Agent.

## Ink-Harness Control Boundary

- One Batch equals one Minipowers Implementation Task, one worktree, one feature branch, and one pull request.
- Do not create `docs/minipowers` or `.git/sdd` artifacts.
- Do not activate Minipowers writing-plans output, subagent-driven-development orchestrator, executing-plans, using-git-worktrees, or finishing-a-development-branch.
- Do not edit the frozen Design, Plan, `.spec-harness/project.yaml`, approvals, review packages, or progress ledger.
- Store reports, review inputs, findings, and raw command output under `{destination.parent.relative_to(root).as_posix()}`.
- A self-review or Minipowers reviewer report cannot pass Batch Gate; Ink-Harness requires an independent Code Review Agent and formal review package.
"""

    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp_name = tempfile.mkstemp(prefix=".task-brief-", dir=destination.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.replace(temp_name, destination)
    except Exception:
        Path(temp_name).unlink(missing_ok=True)
        raise
    return destination


def main():
    parser = argparse.ArgumentParser(description="Build an Ink-Harness Minipowers Batch task brief.")
    parser.add_argument("--project-root", required=True)
    parser.add_argument("--change-id", required=True)
    parser.add_argument("--batch-id", required=True)
    parser.add_argument("--output")
    args = parser.parse_args()
    try:
        path = build_task_brief(
            args.project_root,
            args.change_id,
            args.batch_id,
            output=args.output,
        )
    except (OSError, ValueError, MinipowersAdapterError) as error:
        print(error, file=sys.stderr)
        return 1
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
