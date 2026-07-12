#!/usr/bin/env python3
import argparse
import hashlib
import os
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
    binding_registry_path,
    load_binding_registry,
    parse_markdown_artifact,
    release_repository_binding,
    repository_state_lock,
    resolve_project_path,
    section_text,
    write_binding_registry,
)
from validate_config import validate_project_config
from validate_design import validate_design
from validate_plan import validate_plan
from route_phase import _completed_batches, route_phase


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


def _head_bytes(root, source_commit, path, label):
    try:
        relative = path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError as error:
        raise MinipowersAdapterError(f"{label} must be inside project root") from error
    result = subprocess.run(
        ["git", "-C", str(root), "show", f"{source_commit}:{relative}"],
        check=False,
        capture_output=True,
    )
    if result.returncode != 0:
        raise MinipowersAdapterError(f"{label} must exist in repository HEAD")
    current = path.read_bytes()
    if current != result.stdout:
        raise MinipowersAdapterError(f"{label} must match repository HEAD")
    return current


def _batch_metadata(batch_id, batch_body):
    match = re.search(r"```yaml batch-metadata\s*\n(.*?)```", batch_body, re.DOTALL)
    if not match:
        raise MinipowersAdapterError(f"Batch {batch_id} is missing batch-metadata")
    try:
        metadata = yaml.safe_load(match.group(1))
    except yaml.YAMLError as error:
        raise MinipowersAdapterError(f"Batch {batch_id} has invalid batch-metadata") from error
    if not isinstance(metadata, dict) or metadata.get("id") != batch_id:
        raise MinipowersAdapterError(f"Batch {batch_id} has invalid batch-metadata")
    return metadata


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
    batch_ids = set(re.findall(r"\bAC-[A-Z0-9-]+\b", batch_body))
    acceptance = section_text(design_body, "Acceptance Criteria")
    criteria = list(
        re.finditer(r"^- `(?P<id>AC-[A-Z0-9-]+)`.*$", acceptance, re.MULTILINE)
    )
    selected = []
    for index, match in enumerate(criteria):
        if match.group("id") not in batch_ids:
            continue
        end = criteria[index + 1].start() if index + 1 < len(criteria) else len(acceptance)
        selected.append(acceptance[match.start():end].rstrip())
    return "\n".join(selected) or "No matching Acceptance Criteria text found."


def _task_brief_path(root, change_id, batch_id):
    destination = (
        root
        / ".spec-harness"
        / "runs"
        / change_id
        / "batches"
        / batch_id
        / "task-brief.md"
    ).resolve()
    try:
        destination.relative_to(root.resolve())
    except ValueError as error:
        raise MinipowersAdapterError("task brief must stay inside project root") from error
    return destination


def _require_clean_batch_files(root, files):
    status = _git(
        root,
        "status",
        "--porcelain=v1",
        "--untracked-files=all",
        "--",
        *files,
    )
    if status:
        raise MinipowersAdapterError("Batch-owned files must be clean in the source workspace")


def _registered_worktree(root, worktree_path, source_commit, config):
    if not config["worktrees"].get("enabled"):
        raise MinipowersAdapterError("worktrees.enabled must be true")
    requested = Path(worktree_path).resolve()
    if requested == root:
        raise MinipowersAdapterError("Batch requires a registered dedicated worktree")
    records = {}
    for block in _git(root, "worktree", "list", "--porcelain").split("\n\n"):
        record = {}
        for line in block.splitlines():
            key, _, value = line.partition(" ")
            record[key] = value
        if record.get("worktree"):
            records[Path(record["worktree"]).resolve()] = record
    record = records.get(requested)
    if record is None:
        raise MinipowersAdapterError("Batch requires a registered dedicated worktree")
    branch_ref = record.get("branch", "")
    prefix = "refs/heads/"
    if not branch_ref.startswith(prefix):
        raise MinipowersAdapterError("registered dedicated worktree must use a feature branch")
    branch = branch_ref.removeprefix(prefix)
    if not branch.startswith(config["worktrees"]["branch_prefix"]):
        raise MinipowersAdapterError("worktree branch must use the configured branch prefix")
    if record.get("HEAD") != source_commit:
        raise MinipowersAdapterError("worktree must start at the task brief source commit")
    if _git(requested, "status", "--porcelain=v1", "--untracked-files=all"):
        raise MinipowersAdapterError("worktree must be clean before task dispatch")
    return requested, branch


def _require_completed_dependencies(batch, lifecycle):
    completed = set(lifecycle.get("completed_batches", []))
    for dependency in batch.get("depends_on", []):
        if dependency not in completed:
            raise MinipowersAdapterError(f"dependency {dependency} is not complete")


def _require_executable_lifecycle(lifecycle, batch_id, batch):
    if lifecycle.get("task_type") not in {"execute", "resume"}:
        raise MinipowersAdapterError(
            "lifecycle is not ready for execution: "
            f"{lifecycle.get('current_state')} -> {lifecycle.get('target_state')}"
        )
    if batch_id in lifecycle.get("completed_batches", []):
        raise MinipowersAdapterError(f"Batch {batch_id} is already complete")
    _require_completed_dependencies(batch, lifecycle)


def _brief_metadata(path):
    try:
        metadata, _, _ = parse_markdown_artifact(path)
    except (OSError, ValueError, yaml.YAMLError) as error:
        raise MinipowersAdapterError(f"invalid existing task brief: {path}") from error
    return metadata


def _require_unique_binding(root, change_id, batch_id, worktree, branch):
    runs_root = root / ".spec-harness" / "runs"
    if not runs_root.is_dir():
        return
    for path in sorted(runs_root.glob("*/batches/*/task-brief.md")):
        metadata = _brief_metadata(path)
        other_change_id = path.parents[2].name
        other_id = metadata.get("batch_id")
        if other_change_id == change_id and other_id == batch_id:
            continue
        progress = runs_root / other_change_id / "progress.md"
        if other_id in set(_completed_batches(root, progress)):
            continue
        try:
            same_worktree = Path(str(metadata.get("worktree", ""))).resolve() == worktree
        except (OSError, RuntimeError):
            same_worktree = False
        if same_worktree or metadata.get("branch") == branch:
            raise MinipowersAdapterError(
                "worktree or branch is already bound to active "
                f"Change {other_change_id} Batch {other_id}"
            )


def _claim_repo_binding(root, binding):
    bindings = load_binding_registry(root)
    for existing in bindings:
        same_batch = (
            existing.get("change_id") == binding["change_id"]
            and existing.get("batch_id") == binding["batch_id"]
        )
        if same_batch:
            if existing == binding:
                return False
            raise MinipowersAdapterError(
                f"Batch {binding['batch_id']} task brief cannot be rebound"
            )
        if (
            existing.get("worktree") == binding["worktree"]
            or existing.get("branch") == binding["branch"]
        ):
            raise MinipowersAdapterError(
                "worktree or branch is already bound to active "
                f"Change {existing.get('change_id')} Batch {existing.get('batch_id')}"
            )
    write_binding_registry(root, [*bindings, binding])
    return True


def _validate_snapshot(root, design_bytes, plan_bytes):
    with tempfile.TemporaryDirectory() as directory:
        snapshot = Path(directory)
        design_path = snapshot / "implement-design.md"
        plan_path = snapshot / "implement-plan.md"
        design_path.write_bytes(design_bytes)
        plan_path.write_bytes(plan_bytes)
        errors = sorted(
            set(
                validate_design(design_path, project_root=root)
                + validate_plan(plan_path, design_path)
            )
        )
        if errors:
            raise MinipowersAdapterError("; ".join(errors))
        design_metadata, design_body, _ = parse_markdown_artifact(design_path)
        plan_metadata, plan_body, _ = parse_markdown_artifact(plan_path)
    return design_metadata, design_body, plan_metadata, plan_body


def build_task_brief(
    project_root,
    change_id,
    batch_id,
    *,
    worktree_path,
    implementation_agent,
):
    root = Path(project_root).resolve()
    _safe_change_id(change_id)
    _safe_batch_id(batch_id)
    if not isinstance(implementation_agent, str) or not implementation_agent.strip():
        raise MinipowersAdapterError("implementation_agent is required")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._@/-]*", implementation_agent):
        raise MinipowersAdapterError("implementation_agent must be a safe ID")
    source_commit = _git(root, "rev-parse", "HEAD")
    config_path = root / ".spec-harness" / "project.yaml"
    if not config_path.is_file():
        raise MinipowersAdapterError("canonical .spec-harness/project.yaml is required")
    config_bytes = _head_bytes(root, source_commit, config_path, "project config")
    try:
        config = yaml.safe_load(config_bytes)
    except yaml.YAMLError as error:
        raise MinipowersAdapterError("invalid project YAML") from error
    if not isinstance(config, dict):
        raise MinipowersAdapterError("project config must be a mapping")
    config_errors = validate_project_config(config, root)
    if config_errors:
        raise MinipowersAdapterError("invalid project adapter: " + "; ".join(config_errors))

    changes_dir = resolve_project_path(root, config["documents"]["changes_dir"])
    change_root = changes_dir / change_id
    design_path = change_root / config["change_packet"]["design_file"]
    plan_path = change_root / config["change_packet"]["plan_file"]
    design_bytes = _head_bytes(root, source_commit, design_path, "design artifact")
    plan_bytes = _head_bytes(root, source_commit, plan_path, "plan artifact")
    design_metadata, design_body, plan_metadata, plan_body = _validate_snapshot(
        root, design_bytes, plan_bytes
    )
    batch_body = _batch_section(plan_body, batch_id).strip()
    batch = _batch_metadata(batch_id, batch_body)
    _require_clean_batch_files(root, batch["files"])
    worktree, branch = _registered_worktree(root, worktree_path, source_commit, config)
    lifecycle = route_phase(root, change_id)
    _require_executable_lifecycle(lifecycle, batch_id, batch)
    destination = _task_brief_path(root, change_id, batch_id)
    evidence_dir = destination.parent / "evidence"

    frontmatter = yaml.safe_dump(
        {
            "change_id": change_id,
            "batch_id": batch_id,
            "source_commit": source_commit,
            "worktree": str(worktree),
            "branch": branch,
            "implementation_agent": implementation_agent,
            "pr_required": True,
            "design_revision": design_metadata["revision"],
            "plan_revision": plan_metadata["revision"],
            "design_sha256": hashlib.sha256(design_bytes).hexdigest(),
            "plan_sha256": hashlib.sha256(plan_bytes).hexdigest(),
            "project_config_sha256": hashlib.sha256(config_bytes).hexdigest(),
        },
        sort_keys=False,
    ).strip()
    content = f"""---
{frontmatter}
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

- Use Minipowers test-driven-development for behavior changes. Observe RED before implementation and GREEN afterward, and keep tests green through REFACTOR. Intermediate RED, GREEN, and REFACTOR output is transient by default and is not Gate evidence; summarize decisive commands in `implementation-report.md` only when useful.
- Build one deduplicated final required-check execution set from Verification Matrix mappings and configured Pre-Merge checks. Run each unique command once on the final Batch commit; one result may satisfy multiple Acceptance Criteria or required-check mappings when its scope covers them.
- Use systematic-debugging for failures. Minipowers verification-before-completion uses the same final Ink verification run. Do not run a duplicate suite solely for Minipowers or because the same command appears in multiple mappings.
- Commit coherent, revertible steps on this Batch branch.
- Report `DONE`, `DONE_WITH_CONCERNS`, `NEEDS_CONTEXT`, `DESIGN_BLOCKED`, or `BATCH_BLOCKED` with commit SHAs, files, commands, final evidence paths, and concerns.
- Do not dispatch another Implementation Agent.

## Ink-Harness Control Boundary

- One Batch equals one Minipowers Implementation Task, one worktree, one feature branch, and one pull request.
- Do not create `docs/minipowers` or `.git/sdd` artifacts.
- Do not activate Minipowers writing-plans output, subagent-driven-development orchestrator, executing-plans, using-git-worktrees, or finishing-a-development-branch.
- Do not edit the frozen Design, Plan, `.spec-harness/project.yaml`, approvals, review packages, or progress ledger.
- Store optional TDD and debugging summaries in `{destination.parent.relative_to(root).as_posix()}/implementation-report.md`; they remain auxiliary. Store only final required-check raw output under `{evidence_dir.relative_to(root).as_posix()}` as Gate evidence.
- A self-review or Minipowers reviewer report cannot pass Batch Gate; Ink-Harness requires an independent Code Review Agent and formal review package.
"""

    encoded = content.encode("utf-8")
    with repository_state_lock(root):
        if _git(root, "rev-parse", "HEAD") != source_commit:
            raise MinipowersAdapterError("repository HEAD changed while building the task brief")
        if _head_bytes(root, source_commit, config_path, "project config") != config_bytes:
            raise MinipowersAdapterError("project config changed while building the task brief")
        if _head_bytes(root, source_commit, design_path, "design artifact") != design_bytes:
            raise MinipowersAdapterError("design artifact changed while building the task brief")
        if _head_bytes(root, source_commit, plan_path, "plan artifact") != plan_bytes:
            raise MinipowersAdapterError("plan artifact changed while building the task brief")
        _require_clean_batch_files(root, batch["files"])
        checked_worktree, checked_branch = _registered_worktree(
            root, worktree_path, source_commit, config
        )
        if checked_worktree != worktree or checked_branch != branch:
            raise MinipowersAdapterError("worktree binding changed while building the task brief")
        lifecycle = route_phase(root, change_id)
        _require_executable_lifecycle(lifecycle, batch_id, batch)
        _require_unique_binding(root, change_id, batch_id, worktree, branch)
        binding = {
            "change_id": change_id,
            "batch_id": batch_id,
            "project_root": str(root),
            "worktree": str(worktree),
            "branch": branch,
            "implementation_agent": implementation_agent,
            "source_commit": source_commit,
            "brief_sha256": hashlib.sha256(encoded).hexdigest(),
        }
        created_binding = _claim_repo_binding(root, binding)
        try:
            if destination.exists():
                if destination.read_bytes() == encoded:
                    return destination
                raise MinipowersAdapterError(f"Batch {batch_id} task brief cannot be rebound")

            destination.parent.mkdir(parents=True, exist_ok=True)
            descriptor, temp_name = tempfile.mkstemp(
                prefix=".task-brief-", dir=destination.parent
            )
            try:
                with os.fdopen(descriptor, "wb") as handle:
                    handle.write(encoded)
                os.link(temp_name, destination)
            except FileExistsError:
                if destination.read_bytes() != encoded:
                    raise MinipowersAdapterError(
                        f"Batch {batch_id} task brief cannot be rebound"
                    )
            finally:
                Path(temp_name).unlink(missing_ok=True)
        except Exception:
            if created_binding:
                release_repository_binding(root, change_id, batch_id)
            raise
    return destination


def main():
    parser = argparse.ArgumentParser(description="Build an Ink-Harness Minipowers Batch task brief.")
    parser.add_argument("--project-root", required=True)
    parser.add_argument("--change-id", required=True)
    parser.add_argument("--batch-id", required=True)
    parser.add_argument("--worktree", required=True)
    parser.add_argument("--implementation-agent", required=True)
    args = parser.parse_args()
    try:
        path = build_task_brief(
            args.project_root,
            args.change_id,
            args.batch_id,
            worktree_path=args.worktree,
            implementation_agent=args.implementation_agent,
        )
    except (OSError, ValueError, MinipowersAdapterError) as error:
        print(error, file=sys.stderr)
        return 1
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
