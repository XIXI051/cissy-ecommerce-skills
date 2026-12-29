#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate the shared handoff contract between Walmart suite skills."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

REQUIRED_FIELDS = [
    "from_skill",
    "to_skill",
    "product_id",
    "category",
    "status",
    "artifacts",
    "evidence",
    "blocking_reasons",
    "next_action",
]
ALLOWED_STATUSES = {"READY", "CONDITIONAL", "BLOCKED"}

def validate_handoff(data: Any, base_dir: Optional[Path] = None) -> List[str]:
    if not isinstance(data, dict):
        return ["root must be an object"]
    errors: List[str] = []
    for field in REQUIRED_FIELDS:
        if field not in data:
            errors.append(f"missing {field}")
    for field in ("from_skill", "to_skill", "product_id"):
        if not isinstance(data.get(field), str) or not data.get(field, "").strip():
            errors.append(f"{field} must be a non-empty string")
    status = str(data.get("status") or "").upper()
    if status not in ALLOWED_STATUSES:
        errors.append(f"status must be one of {sorted(ALLOWED_STATUSES)}")
    for field in ("artifacts", "evidence", "blocking_reasons"):
        if not isinstance(data.get(field), list):
            errors.append(f"{field} must be a list")
    blocking = data.get("blocking_reasons")
    if status == "BLOCKED" and isinstance(blocking, list) and not blocking:
        errors.append("blocking_reasons required when status is BLOCKED")
    if status == "READY" and isinstance(blocking, list) and blocking:
        errors.append("blocking_reasons must be empty when status is READY")
    if status == "READY":
        artifacts = data.get("artifacts")
        evidence = data.get("evidence")
        if not isinstance(artifacts, list) or not artifacts:
            errors.append("READY requires at least one artifact")
        if not isinstance(evidence, list) or not evidence:
            errors.append("READY requires traceable evidence")
        if base_dir is not None and isinstance(artifacts, list):
            existing = [Path(str(item)) for item in artifacts if (base_dir / str(item)).is_file()]
            if not existing:
                errors.append("READY artifact paths do not exist under base directory")
    if not isinstance(data.get("next_action"), str) or not data.get("next_action", "").strip():
        errors.append("next_action must be a non-empty string")
    return errors

def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a Walmart suite handoff")
    parser.add_argument("--input", required=True)
    parser.add_argument("--base-dir")
    args = parser.parse_args()
    try:
        data = json.loads(Path(args.input).read_text(encoding="utf-8"))
        errors = validate_handoff(data, Path(args.base_dir).expanduser().resolve() if args.base_dir else None)
    except (OSError, json.JSONDecodeError, TypeError) as exc:
        print(json.dumps({"ok": False, "errors": [str(exc)]}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({"ok": not errors, "errors": errors}, ensure_ascii=False, indent=2))
    return 0 if not errors else 2

if __name__ == "__main__":
    raise SystemExit(main())