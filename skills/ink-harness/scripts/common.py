from contextlib import contextmanager
import fcntl
import json
import os
import re
import subprocess
import tempfile
from copy import deepcopy
from pathlib import Path

import yaml


SECRET_KEY_PARTS = ("token", "secret", "password", "api_key", "private_key")
SECRET_VALUE_PATTERN = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\bBearer\s+[A-Za-z0-9._-]{8,}|\b(?:sk|ghp|github_pat|xox[baprs])[-_][A-Za-z0-9_-]{8,}",
    re.IGNORECASE,
)


@contextmanager
def repository_state_lock(project_root):
    lock_path = repository_state_dir(project_root) / ".state.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def repository_state_dir(project_root):
    root = Path(project_root).resolve()
    result = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--git-common-dir"],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise ValueError("project root must be a Git repository")
    common_dir = Path(result.stdout.strip())
    if not common_dir.is_absolute():
        common_dir = root / common_dir
    return common_dir.resolve() / "ink-harness"


def binding_registry_path(project_root):
    return repository_state_dir(project_root) / "bindings.json"


def load_binding_registry(project_root):
    path = binding_registry_path(project_root)
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError("repository binding registry is invalid") from error
    bindings = data.get("bindings") if isinstance(data, dict) else None
    if not isinstance(bindings, list) or not all(isinstance(item, dict) for item in bindings):
        raise ValueError("repository binding registry is invalid")
    return bindings


def write_binding_registry(project_root, bindings):
    path = binding_registry_path(project_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(
        {"version": 1, "bindings": bindings},
        ensure_ascii=True,
        indent=2,
        sort_keys=True,
    ) + "\n"
    descriptor, temp_name = tempfile.mkstemp(prefix=".bindings-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(payload)
        os.replace(temp_name, path)
    except Exception:
        Path(temp_name).unlink(missing_ok=True)
        raise


def release_repository_binding(project_root, change_id, batch_id):
    bindings = load_binding_registry(project_root)
    remaining = [
        item
        for item in bindings
        if not (item.get("change_id") == change_id and item.get("batch_id") == batch_id)
    ]
    if remaining != bindings:
        write_binding_registry(project_root, remaining)


def load_yaml(path):
    with Path(path).open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration root must be a mapping")
    return data


def write_json(data):
    return json.dumps(data, ensure_ascii=True, indent=2, sort_keys=True)


def secret_key_errors(value, prefix=""):
    errors = []
    if isinstance(value, dict):
        for key, child in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            lowered = str(key).lower()
            if any(part in lowered for part in SECRET_KEY_PARTS):
                errors.append(f"{path}: secret-shaped keys are forbidden")
            errors.extend(secret_key_errors(child, path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            errors.extend(secret_key_errors(child, f"{prefix}[{index}]"))
    return errors


def secret_value_errors(value, prefix=""):
    errors = []
    if isinstance(value, dict):
        for key, child in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            errors.extend(secret_value_errors(child, path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            errors.extend(secret_value_errors(child, f"{prefix}[{index}]"))
    elif isinstance(value, str) and SECRET_VALUE_PATTERN.search(value):
        errors.append(f"{prefix or 'value'}: secret-like value is forbidden")
    return errors


def resolve_project_path(project_root, configured_path):
    root = Path(project_root).resolve()
    resolved = (root / configured_path).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as error:
        raise ValueError("path escapes project root") from error
    return resolved


def parse_markdown_artifact(path):
    text = Path(path).read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise ValueError("missing YAML frontmatter")
    try:
        _, frontmatter, body = text.split("---\n", 2)
    except ValueError as error:
        raise ValueError("unterminated YAML frontmatter") from error
    metadata = yaml.safe_load(frontmatter)
    if not isinstance(metadata, dict):
        raise ValueError("frontmatter must be a mapping")
    headings = [match.group(1).strip() for match in re.finditer(r"^## (.+)$", body, re.MULTILINE)]
    return metadata, body, headings


def section_text(body, heading):
    match = re.search(
        rf"^## {re.escape(heading)}\s*$\n(.*?)(?=^## |\Z)",
        body,
        re.MULTILINE | re.DOTALL,
    )
    return match.group(1).strip() if match else ""


def deep_merge(base, override):
    result = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = deepcopy(value)
    return result


def validate_schema(value, schema, path=""):
    errors = []
    expected_type = schema.get("type")
    type_map = {
        "object": dict,
        "array": list,
        "string": str,
        "integer": int,
        "boolean": bool,
    }
    if expected_type:
        expected_types = expected_type if isinstance(expected_type, list) else [expected_type]
        matches = any(
            expected == "null" and value is None
            or expected in type_map
            and isinstance(value, type_map[expected])
            and not (expected == "integer" and isinstance(value, bool))
            for expected in expected_types
        )
        if not matches:
            label = " or ".join(expected_types)
            return [f"{path or 'configuration'}: expected {label}"]

    if "const" in schema and value != schema["const"]:
        expected = str(schema["const"]).lower() if isinstance(schema["const"], bool) else schema["const"]
        errors.append(f"{path or 'configuration'}: expected {expected}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path or 'configuration'}: expected {' or '.join(map(str, schema['enum']))}")
    if isinstance(value, str) and len(value) < schema.get("minLength", 0):
        errors.append(f"{path or 'configuration'}: must not be empty")
    if isinstance(value, int) and not isinstance(value, bool) and "minimum" in schema:
        if value < schema["minimum"]:
            errors.append(f"{path or 'configuration'}: expected integer >= {schema['minimum']}")

    if isinstance(value, dict):
        properties = schema.get("properties", {})
        for required in schema.get("required", []):
            if required not in value:
                child = f"{path}.{required}" if path else required
                errors.append(f"{child}: required")
        if schema.get("additionalProperties") is False:
            for key in value:
                if key not in properties:
                    child = f"{path}.{key}" if path else key
                    errors.append(f"{child}: unsupported field")
        for key, child_value in value.items():
            if key in properties:
                child_path = f"{path}.{key}" if path else key
                errors.extend(validate_schema(child_value, properties[key], child_path))

    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{path or 'configuration'}: expected at least {schema['minItems']} items")
        if schema.get("uniqueItems") and len({json.dumps(item, sort_keys=True) for item in value}) != len(value):
            errors.append(f"{path or 'configuration'}: duplicate items are forbidden")
        item_schema = schema.get("items")
        if item_schema:
            for index, item in enumerate(value):
                errors.extend(validate_schema(item, item_schema, f"{path}[{index}]"))
    return errors
