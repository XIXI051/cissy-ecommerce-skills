#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Live Sorftime collection runner for the Walmart suite.

The runner is intentionally explicit: it only makes live calls when the user
passes --live and a ProductId/NodeId. All calls go through guarded_call.py.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[2]
SERVICE_URL = "https://open.sorftime.com/"
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from data_gateway import call_endpoint

def _core_root() -> Path:
    for path in (
        ROOT / "walmart-chain-v2-tag",
        Path.home() / ".codex" / "skills" / "walmart-chain-v2-tag",
        Path.home() / ".workbuddy" / "skills" / "walmart-chain-v2-tag",
    ):
        if (path / "scripts" / "preflight_guard.py").is_file():
            return path.resolve()
    raise FileNotFoundError("walmart-chain-v2-tag >= 2.3.2 not found")

def normalize_category(payload: Any, product_id: str, node_id: str) -> Dict[str, Any]:
    rows = payload.get("Data", payload) if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        raise ValueError("CategoryRequest Data must be a list")
    unique: Dict[str, Dict[str, Any]] = {}
    for item in rows:
        if not isinstance(item, dict) or item.get("ProductId") in (None, ""):
            continue
        pid = str(item["ProductId"])
        if pid not in unique:
            unique[pid] = item
    normalized = []
    for item in unique.values():
        price = (item.get("Price") or 0) / 100 if item.get("Price") else 0
        units = item.get("ListingSalesVolumeOfMonth") or 0
        normalized.append(
            {
                "product_id": str(item.get("ProductId")),
                "title": item.get("Title"),
                "brand": item.get("Brand"),
                "seller": item.get("Seller"),
                "shiped_by": item.get("Shipedby"),
                "price_usd": price,
                "monthly_units": units,
                "monthly_revenue_usd": round(price * units, 2),
                "reviews": item.get("ReviewsCount"),
                "rating": item.get("Ratings"),
                "parent_product_id": item.get("ParentProductId"),
                "photo": (item.get("Photo") or [None])[0],
            }
        )
    normalized.sort(key=lambda row: (row["monthly_units"], row["monthly_revenue_usd"]), reverse=True)
    top20 = normalized[:20]
    bands = {"<$10": 0, "$10-14.99": 0, "$15-19.99": 0, "$20-29.99": 0, "$30-49.99": 0, "$50+": 0}
    for row in normalized:
        price = row["price_usd"]
        if price < 10:
            bands["<$10"] += 1
        elif price < 15:
            bands["$10-14.99"] += 1
        elif price < 20:
            bands["$15-19.99"] += 1
        elif price < 30:
            bands["$20-29.99"] += 1
        elif price < 50:
            bands["$30-49.99"] += 1
        else:
            bands["$50+"] += 1
    brand_units: Dict[str, int] = {}
    seller_units: Dict[str, int] = {}
    ship_units: Dict[str, int] = {}
    for row in normalized:
        brand = str(row.get("brand") or "Unknown")
        seller = str(row.get("seller") or "Unknown")
        shipping = str(row.get("shiped_by") or "Unknown")
        brand_units[brand] = brand_units.get(brand, 0) + row["monthly_units"]
        seller_units[seller] = seller_units.get(seller, 0) + row["monthly_units"]
        ship_units[shipping] = ship_units.get(shipping, 0) + row["monthly_units"]
    total_units = sum(row["monthly_units"] for row in normalized)
    return {
        "source": "Sorftime CategoryRequest live",
        "captured_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "product_id": product_id,
        "node_id": node_id,
        "category": _category_name(rows),
        "raw_rows": len(rows),
        "sample_size": len(normalized),
        "monthly_units_total": total_units,
        "monthly_revenue_usd_total": round(sum(row["monthly_revenue_usd"] for row in normalized), 2),
        "top10_sales_share": round(sum(row["monthly_units"] for row in normalized[:10]) / total_units, 4) if total_units else 0,
        "top20_sales_share": round(sum(row["monthly_units"] for row in top20) / total_units, 4) if total_units else 0,
        "price_band_usd": bands,
        "top_brands": sorted(brand_units.items(), key=lambda item: item[1], reverse=True)[:15],
        "top_sellers": sorted(seller_units.items(), key=lambda item: item[1], reverse=True)[:15],
        "shiped_by": sorted(ship_units.items(), key=lambda item: item[1], reverse=True),
        "top20": top20,
        "data_gaps": ["CategoryRequest is a sample, not full-market census", "Duplicates removed by ProductId"],
    }

def _category_name(rows: List[Any]) -> str:
    for item in rows:
        if isinstance(item, dict):
            path = item.get("NodePath")
            if isinstance(path, list) and path:
                return str(path[0])
    return "UNKNOWN_CATEGORY"

def normalize_keywords(payload: Any, product_id: str) -> Dict[str, Any]:
    rows = payload.get("Data", payload) if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        raise ValueError("ProductRequestKeyword Data must be a list")
    items = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        keyword = row.get("Keyword") if isinstance(row.get("Keyword"), dict) else row
        name = keyword.get("Keyword")
        if not name:
            continue
        items.append(
            {
                "keyword": name,
                "search_volume": keyword.get("SearchVolume"),
                "product_count": keyword.get("ProductCount"),
                "rank": keyword.get("Rank"),
                "show_share": row.get("ShowShare"),
                "avg_price_usd": (keyword.get("SearchFirstPageAvgPrice") or 0) / 100 if keyword.get("SearchFirstPageAvgPrice") else None,
                "avg_reviews": keyword.get("SearchFirstPageAvgReviews"),
                "avg_star": keyword.get("SearchFirstPageAvgStar"),
                "source": "Sorftime ProductRequestKeyword",
            }
        )
    return {
        "source": "Sorftime ProductRequestKeyword live",
        "captured_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "product_id": product_id,
        "items": items,
        "cpc_available": False,
        "notes": ["Walmart CPC/bid fields are unavailable; do not infer CPC, ACOS or ROAS."],
    }

def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def _guarded_core(
    project: Path,
    core: Path,
    stage: str,
    endpoint: str,
    params: Dict[str, Any],
    output: Path,
    max_credits: Optional[int] = None,
) -> Any:
    payload, _ = call_endpoint(
        endpoint=endpoint,
        params=params,
        project=project,
        stage=stage,
        core_skill=str(core),
        max_credits=max_credits,
        preflight=False,
        output=output,
    )
    return payload

def main() -> int:
    parser = argparse.ArgumentParser(description="Run a guarded live Walmart data collection")
    parser.add_argument("--project", required=True)
    parser.add_argument("--node-id", required=True)
    parser.add_argument("--product-id", required=True)
    parser.add_argument("--opportunity-score")
    parser.add_argument("--score-input")
    parser.add_argument("--inventory", action="store_true", help="also run the public PDP inventory checker")
    parser.add_argument("--orchestrate", action="store_true", help="run fullchain state machine after collection")
    parser.add_argument("--max-credits", type=int, default=100)
    args = parser.parse_args()
    project = Path(args.project).expanduser().resolve()
    wm = project / ".codex-walmart"
    wm.mkdir(parents=True, exist_ok=True)
    if not (wm / "opportunity_score.json").is_file() and args.opportunity_score:
        (wm / "opportunity_score.json").write_text(Path(args.opportunity_score).expanduser().read_text(encoding="utf-8"), encoding="utf-8")
    if not (wm / "opportunity_input.json").is_file() and args.score_input:
        (wm / "opportunity_input.json").write_text(Path(args.score_input).expanduser().read_text(encoding="utf-8"), encoding="utf-8")
    try:
        core = _core_root()
        preflight = subprocess.run(
            [sys.executable, str(core / "scripts" / "preflight_guard.py"), "--channel", "auto", "--required", "1", "--json"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        _write(wm / "preflight_live.json", json.loads(preflight.stdout) if preflight.stdout else {"raw": preflight.stderr})
        if preflight.returncode != 0:
            raise RuntimeError("Sorftime preflight is not ready")
        category_raw = _guarded_core(
            project,
            core,
            "market-analysis",
            "CategoryRequest",
            {"NodePath": args.node_id},
            wm / "api" / "category_request.json",
            args.max_credits,
        )
        _write(project / "data" / "processed" / "market.json", normalize_category(category_raw, args.product_id, args.node_id))
        product_raw = _guarded_core(
            project,
            core,
            "market-analysis",
            "ProductRequest",
            {"ProductId": args.product_id},
            wm / "api" / "product_request.json",
            args.max_credits,
        )
        _write(project / "data" / "raw" / f"product_{args.product_id}.json", product_raw)
        keywords_raw = _guarded_core(
            project,
            core,
            "keywords",
            "ProductRequestKeyword",
            {"ProductId": args.product_id, "PageIndex": 1, "PageSize": 20},
            wm / "api" / "product_keywords.json",
            args.max_credits,
        )
        _write(project / "data" / "processed" / "keyword_analysis.json", normalize_keywords(keywords_raw, args.product_id))
        if args.inventory:
            inventory_output = wm / "inventory_snapshot.json"
            inventory = subprocess.run(
                [
                    sys.executable,
                    str(core / "scripts" / "inventory_check.py"),
                    "--item-id",
                    args.product_id,
                    "--output",
                    str(inventory_output),
                ],
                capture_output=True,
                text=True,
                timeout=180,
            )
            if inventory.returncode != 0:
                raise RuntimeError("public inventory check failed")
        if args.orchestrate:
            trace = subprocess.run(
                [sys.executable, str(ROOT / "walmart-fullchain" / "scripts" / "orchestrate.py"), "--project", str(project), "--output", str(wm / "fullchain_trace.json")],
                capture_output=True,
                text=True,
                timeout=180,
            )
            if trace.returncode != 0:
                raise RuntimeError(trace.stderr[:500])
        print(json.dumps({"ok": True, "project": str(project), "service_url": SERVICE_URL}, ensure_ascii=False, indent=2))
        return 0
    except (FileNotFoundError, RuntimeError, OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        _write(wm / "live_runner_error.json", {"ok": False, "error": str(exc), "service_url": SERVICE_URL})
        print(json.dumps({"ok": False, "error": str(exc), "service_url": SERVICE_URL}, ensure_ascii=False, indent=2))
        return 2

if __name__ == "__main__":
    raise SystemExit(main())