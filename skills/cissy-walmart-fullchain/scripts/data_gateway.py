#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Single controlled gateway for every live Sorftime call."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

ROOT = Path(__file__).resolve().parents[2]
SERVICE_URL = "https://open.sorftime.com/"

def find_core(explicit: Optional[str] = None) -> Path:
    if explicit:
        root = Path(explicit).expanduser().resolve()
    else:
        candidates = [
            ROOT / "walmart-chain-v2-tag",
            Path.home() / ".codex" / "skills" / "walmart-chain-v2-tag",
            Path.home() / ".workbuddy" / "skills" / "walmart-chain-v2-tag",
        ]
        root = next(
            (
                path.resolve()
                for path in candidates
                if (path / "scripts" / "preflight_guard.py").is_file()
                and (path / "scripts" / "sorftime_call.sh").is_file()
            ),
            Path(""),
        )
    if not root or not (root / "scripts" / "preflight_guard.py").is_file() or not (root / "scripts" / "sorftime_call.sh").is_file():
        raise FileNotFoundError("walmart-chain-v2-tag with preflight_guard.py and sorftime_call.sh not found")
    return root

def run_preflight(core: Path) -> Dict[str, Any]:
    completed = subprocess.run(
        [sys.executable, str(core / "scripts" / "preflight_guard.py"), "--channel", "auto", "--required", "1", "--json"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"preflight failed: {completed.stdout or completed.stderr}; {SERVICE_URL}")
    try:
        return json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"preflight returned invalid JSON: {exc}") from exc

def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def call_endpoint(
    endpoint: str,
    params: Dict[str, Any],
    project: Path,
    stage: str,
    *,
    core_skill: Optional[str] = None,
    max_credits: Optional[int] = None,
    preflight: bool = True,
    output: Optional[Path] = None,
    domain: str = "21",
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    core = find_core(core_skill)
    if preflight:
        preflight_result = run_preflight(core)
        balance = preflight_result.get("balance")
        if max_credits is not None and isinstance(balance, (int, float)) and balance < max_credits:
            raise RuntimeError(f"insufficient balance before call: balance={balance}, required<={max_credits}; {SERVICE_URL}")
    wrapper = ROOT / "walmart-fullchain" / "scripts" / "guarded_call.py"
    command = [
        sys.executable,
        str(wrapper),
        "--stage",
        stage,
        "--mode",
        "quiet",
        "--",
        str(core / "scripts" / "sorftime_call.sh"),
        endpoint,
        json.dumps(params, ensure_ascii=False),
        "--domain",
        domain,
    ]
    completed = subprocess.run(command, capture_output=True, text=True, timeout=180)
    if completed.returncode != 0:
        raise RuntimeError(
            f"{endpoint} failed with exit {completed.returncode}: "
            f"{(completed.stderr or completed.stdout).strip()[:800]}; {SERVICE_URL}"
        )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{endpoint} returned invalid JSON: {exc}") from exc
    consumed = payload.get("RequestConsumed")
    if max_credits is not None and isinstance(consumed, (int, float)) and consumed > max_credits:
        raise RuntimeError(f"{endpoint} consumed {consumed}, above max_credits={max_credits}; {SERVICE_URL}")
    safe_stage = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in stage) or "stage"
    artifact_path = output or (project / ".codex-walmart" / "data_gateway" / safe_stage / f"{endpoint}.json")
    artifact_path = artifact_path.expanduser().resolve()
    _write(artifact_path, payload)
    raw = artifact_path.read_bytes()
    meta_path = artifact_path.with_suffix(".meta.json")
    meta = {
        "schema_version": "1.0",
        "endpoint": endpoint,
        "stage": stage,
        "domain": domain,
        "product_id": str(params.get("ProductId") or params.get("product_id") or ""),
        "node_id": str(params.get("NodePath") or params.get("NodeId") or ""),
        "params": params,
        "captured_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "request_consumed": consumed,
        "request_left": payload.get("RequestLeft"),
        "code": payload.get("Code"),
        "artifact_path": str(artifact_path),
        "meta_path": str(meta_path),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "service_url": SERVICE_URL,
    }
    _write(meta_path, meta)
    return payload, meta

def main() -> int:
    parser = argparse.ArgumentParser(description="Single controlled gateway for Walmart suite live data")
    parser.add_argument("--endpoint", required=True)
    parser.add_argument("--params", required=True, help="JSON object")
    parser.add_argument("--project", required=True)
    parser.add_argument("--stage", required=True)
    parser.add_argument("--core-skill")
    parser.add_argument("--max-credits", type=int)
    parser.add_argument("--output")
    parser.add_argument("--no-preflight", action="store_true")
    args = parser.parse_args()
    try:
        params = json.loads(args.params)
        if not isinstance(params, dict):
            raise ValueError("params must be a JSON object")
        payload, meta = call_endpoint(
            endpoint=args.endpoint,
            params=params,
            project=Path(args.project),
            stage=args.stage,
            core_skill=args.core_skill,
            max_credits=args.max_credits,
            preflight=not args.no_preflight,
            output=Path(args.output) if args.output else None,
        )
    except (ValueError, RuntimeError, FileNotFoundError, OSError, subprocess.TimeoutExpired) as exc:
        print(json.dumps({"ok": False, "error": str(exc), "service_url": SERVICE_URL}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({"ok": True, "meta": meta, "code": payload.get("Code")}, ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())