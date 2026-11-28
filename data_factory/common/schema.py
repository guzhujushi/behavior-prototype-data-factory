"""Shared canonical serialization and authoritative envelope validation."""
import hashlib
import json
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def parse(text):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result
    result = json.loads(text, object_pairs_hook=pairs,
                        parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite number")))
    canonical(result)
    return result


def schema(name):
    return parse((ROOT / "schemas" / (name + ".schema.json")).read_text())


def validate(name, value):
    canonical(value)
    errors = sorted(Draft202012Validator(schema(name)).iter_errors(value), key=lambda e: str(e.path))
    if errors:
        raise ValueError(f"{name}: {errors[0].json_path}: {errors[0].message}")
    return value


def prompt(name):
    aliases = {"reverse_patch": "reverse_translate", "reasoning_action": "reasoning_teacher",
               "project_candidate": "discover_projects", "primitive_proposal": "primitive_ingest"}
    return (ROOT / "prompts" / (aliases.get(name, name) + ".md")).read_text(encoding="utf-8")
