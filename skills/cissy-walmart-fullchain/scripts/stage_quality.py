#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shared artifact quality primitives for every Walmart module stage."""
from __future__ import annotations

import math
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import urlparse

REQUIRED_SCORE_ARTIFACTS = {
    "inventory_snapshot.json",
    "wfs_fee.json",
    "profit_decision.json",
    "compliance_decision.json",
}

def finite_number(value: Any, *, minimum: Optional[float] = None) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    if not math.isfinite(value):
        return False
    return minimum is None or value >= minimum

def positive_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0

def valid_timestamp(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        return True
    except ValueError:
        return False

def valid_url(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)

def artifact_product_id(data: Any) -> str:
    if not isinstance(data, dict):
        return ""
    for key in ("product_id", "ProductId", "source_product_id", "item_id", "selected_product_id", "subject_product_id"):
        value = data.get(key)
        if value not in (None, ""):
            return str(value)
    return ""

def selection_ready(score: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    if score.get("ok") is not True:
        errors.append("ok must be true")
    if not finite_number(score.get("total_score"), minimum=0) or score.get("total_score") > 100:
        errors.append("total_score must be numeric between 0 and 100")
    if not isinstance(score.get("hard_blockers"), list) or score.get("hard_blockers"):
        errors.append("hard_blockers must be empty")
    if not isinstance(score.get("input_errors"), list) or score.get("input_errors"):
        errors.append("input_errors must be empty")
    quality = score.get("artifact_quality")
    if not isinstance(quality, dict):
        errors.append("artifact_quality must be an object")
    else:
        missing = REQUIRED_SCORE_ARTIFACTS - set(quality)
        if missing:
            errors.append("artifact_quality missing: " + ", ".join(sorted(missing)))
        for name in REQUIRED_SCORE_ARTIFACTS & set(quality):
            item = quality.get(name)
            if not isinstance(item, dict) or item.get("status") != "VALID":
                errors.append(f"artifact_quality.{name} must be VALID")
    return errors

def market_errors(market: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    for key in ("product_id", "node_id", "category", "source"):
        if not isinstance(market.get(key), str) or not market.get(key, "").strip():
            errors.append(f"market.{key} must be a non-empty string")
    if not positive_int(market.get("sample_size")):
        errors.append("market.sample_size must be a positive integer")
    if not valid_timestamp(market.get("captured_at")):
        errors.append("market.captured_at must be a valid ISO date")
    bands = market.get("price_band_usd")
    if not isinstance(bands, dict) or not bands or any(not finite_number(v, minimum=0) for v in bands.values()):
        errors.append("market.price_band_usd must be a non-empty numeric object")
    for key in ("top_brands", "top_sellers"):
        if key in market and not isinstance(market[key], list):
            errors.append(f"market.{key} must be a list")
    return errors

def supplier_errors(supplier: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    cost = supplier.get("fob_usd", supplier.get("unit_cost_usd", supplier.get("product_cost_usd")))
    if not finite_number(cost, minimum=0) or cost <= 0:
        errors.append("supplier cost/FOB must be positive numeric")
    if not positive_int(supplier.get("moq")):
        errors.append("supplier MOQ must be positive integer")
    dims = supplier.get("dimensions_in") or supplier.get("package_dimensions_in")
    if not isinstance(dims, dict):
        errors.append("supplier dimensions_in must be an object")
    else:
        values = [dims.get(k) for k in ("longest", "median", "shortest")]
        if not all(finite_number(v, minimum=0) and v > 0 for v in values):
            errors.append("supplier dimensions must contain positive longest/median/shortest")
    if not valid_url(supplier.get("source_url")) and not str(supplier.get("artifact_path") or "").strip():
        errors.append("supplier requires valid source_url or artifact_path")
    return errors

def prompt_errors(prompts: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    if not artifact_product_id(prompts):
        errors.append("image prompts require product_id")
    items = prompts.get("prompts")
    if not isinstance(items, list) or not items:
        return errors + ["image prompts require non-empty prompts array"]
    for index, item in enumerate(items, 1):
        if not isinstance(item, dict):
            errors.append(f"prompts[{index}] must be an object")
            continue
        if not isinstance(item.get("prompt"), str) or not item.get("prompt", "").strip():
            errors.append(f"prompts[{index}] requires prompt")
        if not isinstance(item.get("image_type"), str) or not item.get("image_type", "").strip():
            errors.append(f"prompts[{index}] requires image_type")
    return errors

def voc_errors(data: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    if not artifact_product_id(data):
        errors.append("VOC artifact requires product_id")
    if not valid_timestamp(data.get("captured_at")):
        errors.append("VOC artifact requires valid captured_at")
    if not isinstance(data.get("source"), str) or not data.get("source", "").strip():
        errors.append("VOC artifact requires source")
    signals = [data.get("items"), data.get("themes"), data.get("pain_points")]
    if not any(isinstance(value, list) and value for value in signals):
        errors.append("VOC artifact requires items/themes/pain_points")
    return errors