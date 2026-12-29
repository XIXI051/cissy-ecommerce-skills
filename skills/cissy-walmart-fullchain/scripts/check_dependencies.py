#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Check the installed Walmart core dependency and its version."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Optional

MIN_VERSION = (2, 3, 2)

def version_tuple(value: object):
    match = re.match(r"^\s*(\d+)\.(\d+)\.(\d+)", str(value or ""))
    return tuple(map(int, match.groups())) if match else None

def find_core() -> Optional[Path]:
    here = Path(__file__).resolve()
    candidates = [
        here.parents[2] / "walmart-chain-v2-tag",
        Path.home() / ".codex" / "skills" / "walmart-chain-v2-tag",
        Path.home() / ".workbuddy" / "skills" / "walmart-chain-v2-tag",
    ]
    for path in candidates:
        manifest = path / "public_release_manifest.json"
        if manifest.is_file() and (path / "scripts" / "preflight_guard.py").is_file():
            return path.resolve()
    return None

def main() -> int:
    parser = argparse.ArgumentParser(description="Check Walmart suite core dependency")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    root = find_core()
    if root is None:
        result = {"ok": False, "error": "walmart-chain-v2-tag not installed", "required": ">=2.3.2"}
    else:
        try:
            manifest = json.loads((root / "public_release_manifest.json").read_text(encoding="utf-8"))
            version = str(manifest.get("version") or "")
            ok = version_tuple(version) is not None and version_tuple(version) >= MIN_VERSION
            result = {"ok": bool(ok), "core_skill": str(root), "version": version, "required": ">=2.3.2"}
        except (OSError, json.JSONDecodeError) as exc:
            result = {"ok": False, "core_skill": str(root), "error": str(exc), "required": ">=2.3.2"}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 2

if __name__ == "__main__":
    raise SystemExit(main())