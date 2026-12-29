#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Execute the Walmart suite stage-by-stage and emit a state-machine trace."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[2]
SERVICE_URL = "https://open.sorftime.com/"
MODULES = [
    ("walmart-selection", "选品", 1),
    ("walmart-market-analysis", "市场验证", 2),
    ("walmart-supply-chain", "找货源", 3),
    ("walmart-profit-calc", "利润测算", 4),
    ("walmart-patent-risk", "专利/合规", 5),
    ("walmart-keywords", "关键词词库", 6),
    ("walmart-listing-creator", "Listing", 7),
    ("walmart-image-creator", "图片/Rich Media", 8),
    ("walmart-ad-planning", "广告", 9),
    ("walmart-voc-monitor", "VOC/监控", 10),
]
ALLOWED_STATUSES = {"READY", "CONDITIONAL", "BLOCKED", "FAILED"}

def _load(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

def _product_id(project: Path) -> str:
    for path in (
        project / ".codex-walmart" / "opportunity_score.json",
        project / ".codex-walmart" / "opportunity_input.json",
        project / ".codex-walmart" / "run.json",
    ):
        value = _load(path)
        if isinstance(value, dict):
            for key in ("product_id", "ProductId"):
                if value.get(key):
                    return str(value[key])
    return ""

def _module_specs() -> List[Dict[str, Any]]:
    manifest = _load(ROOT / "scaffold_manifest.json") or _load(ROOT / "walmart-suite-manifest.json") or {}
    modules = manifest.get("modules", []) if isinstance(manifest, dict) else []
    if modules:
        return modules
    return [{"name": name, "label": label, "order": order} for name, label, order in MODULES]

def _run_stage(project: Path, module: str) -> Dict[str, Any]:
    script = ROOT / module / "scripts" / "stage.py"
    if not script.is_file():
        return {"status": "FAILED", "blocking_reasons": [f"stage script missing: {script}"], "summary": {}, "artifacts": []}
    try:
        completed = subprocess.run(
            [sys.executable, str(script), "--project", str(project)],
            capture_output=True,
            text=True,
            timeout=90,
        )
    except subprocess.TimeoutExpired:
        return {"status": "FAILED", "blocking_reasons": ["stage timed out after 90 seconds"], "summary": {}, "artifacts": []}
    if completed.returncode != 0:
        return {
            "status": "FAILED",
            "blocking_reasons": [f"stage exit {completed.returncode}: {completed.stderr.strip()[:500]}"],
            "summary": {},
            "artifacts": [],
        }
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        return {"status": "FAILED", "blocking_reasons": [f"invalid stage JSON: {exc}"], "summary": {}, "artifacts": []}
    status = str(result.get("status") or "FAILED").upper()
    result["status"] = status if status in ALLOWED_STATUSES else "FAILED"
    if result["status"] == "FAILED":
        result.setdefault("blocking_reasons", ["stage returned an invalid status"])
    return result

def build_trace(project: Path) -> Dict[str, Any]:
    modules = _module_specs()
    root_product_id = _product_id(project)
    stages: List[Dict[str, Any]] = []
    halted = False
    halt_reason = ""
    product_ids: List[str] = []
    for index, module in enumerate(modules):
        if halted:
            stages.append(
                {
                    "order": module["order"],
                    "skill": module["name"],
                    "label": module["label"],
                    "status": "NOT_STARTED",
                    "blocking_reasons": [],
                    "summary": {},
                    "artifacts": [],
                    "next_action": f"wait for upstream: {halt_reason}",
                }
            )
            continue
        result = _run_stage(project, module["name"])
        stage_product_id = str(result.get("product_id") or "")
        if stage_product_id:
            product_ids.append(stage_product_id)
        if root_product_id and stage_product_id and stage_product_id != root_product_id:
            result["status"] = "FAILED"
            result.setdefault("blocking_reasons", []).append(
                f"ProductId mismatch: expected {root_product_id}, got {stage_product_id}"
            )
        if not root_product_id and stage_product_id:
            root_product_id = stage_product_id
        status = result.get("status", "FAILED")
        next_name = modules[index + 1]["name"] if index + 1 < len(modules) else "walmart-fullchain"
        stage = {
            "order": module["order"],
            "skill": module["name"],
            "label": module["label"],
            "status": status,
            "blocking_reasons": result.get("blocking_reasons", []),
            "summary": result.get("summary", {}),
            "artifacts": result.get("artifacts", []),
            "handoff": result.get("handoff", {}),
            "next_action": (
                f"invoke {next_name}"
                if status == "READY"
                else ("return to upstream module" if status in {"BLOCKED", "FAILED"} else "review conditional gaps")
            ),
        }
        stages.append(stage)
        if status != "READY":
            halted = True
            halt_reason = f"{module['name']}:{status}"
    blocking_reasons = [
        f"{stage['skill']}: {reason}"
        for stage in stages
        for reason in stage.get("blocking_reasons", [])
    ]
    has_blocked = any(stage["status"] in {"BLOCKED", "FAILED"} for stage in stages)
    has_conditional = any(stage["status"] == "CONDITIONAL" for stage in stages)
    has_not_started = any(stage["status"] == "NOT_STARTED" for stage in stages)
    if has_blocked:
        final_status, final_decision = "BLOCKED", "NO_GO"
    elif has_not_started:
        final_status, final_decision = "IN_PROGRESS", "IN_PROGRESS"
    elif has_conditional:
        final_status, final_decision = "WAITING_REVIEW", "CONDITIONAL_GO"
    elif stages and all(stage["status"] == "READY" for stage in stages):
        final_status, final_decision = "READY", "GO"
    else:
        final_status, final_decision = "FAILED", "NO_GO"
    manifest = _load(ROOT / "scaffold_manifest.json") or _load(ROOT / "walmart-suite-manifest.json") or {}
    return {
        "suite": "Walmart Modular Suite",
        "version": manifest.get("version", "1.1.0"),
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "project": str(project.resolve()),
        "product_id": root_product_id,
        "product_ids_seen": sorted(set(product_ids)),
        "product_id_consistent": len(set(product_ids + ([root_product_id] if root_product_id else []))) <= 1,
        "final_decision": final_decision,
        "final_status": final_status,
        "completion": {
            "executed": sum(1 for stage in stages if stage["status"] != "NOT_STARTED"),
            "total": len(stages),
            "product_id_consistent": len(set(product_ids + ([root_product_id] if root_product_id else []))) <= 1,
        },
        "blocking_reasons": list(dict.fromkeys(blocking_reasons)),
        "service_url": SERVICE_URL,
        "executed_stages": sum(1 for stage in stages if stage["status"] != "NOT_STARTED"),
        "not_started_stages": sum(1 for stage in stages if stage["status"] == "NOT_STARTED"),
        "stages": stages,
    }

def main() -> int:
    parser = argparse.ArgumentParser(description="Execute a Walmart fullchain state-machine trace")
    parser.add_argument("--project", required=True)
    parser.add_argument("--output")
    args = parser.parse_args()
    project = Path(args.project).expanduser().resolve()
    if not project.is_dir():
        print(json.dumps({"ok": False, "errors": ["project not found"]}, ensure_ascii=False, indent=2))
        return 2
    trace = build_trace(project)
    text = json.dumps(trace, ensure_ascii=False, indent=2)
    if args.output:
        output = Path(args.output).expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())