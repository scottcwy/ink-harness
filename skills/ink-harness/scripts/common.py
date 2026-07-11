import json
from pathlib import Path

import yaml


SECRET_KEY_PARTS = ("token", "secret", "password", "api_key", "private_key")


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


def resolve_project_path(project_root, configured_path):
    root = Path(project_root).resolve()
    resolved = (root / configured_path).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as error:
        raise ValueError("path escapes project root") from error
    return resolved
