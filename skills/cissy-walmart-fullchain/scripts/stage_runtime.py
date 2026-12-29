#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Deterministic stage adapter shared by the ten Walmart module skills."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from stage_quality import (
        artifact_product_id as quality_product_id,
        finite_number,
        market_errors,
        prompt_errors,
        selection_ready,
        supplier_errors,
        valid_timestamp,
        voc_errors,
    )
except ImportError:
    from .stage_quality import (
        artifact_product_id as quality_product_id,
        finite_number,
        market_errors,
        prompt_errors,
        selection_ready,
        supplier_errors,
        valid_timestamp,
        voc_errors,
    )

SERVICE_URL = "https://open.sorftime.com/"
CHAIN = [
    "walmart-selection",
    "walmart-market-analysis",
    "walmart-supply-chain",
    "walmart-profit-calc",
    "walmart-patent-risk",
    "walmart-keywords",
    "walmart-listing-creator",
    "walmart-image-creator",
    "walmart-ad-planning",
    "walmart-voc-monitor",
]

def load(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

def first_json(paths: List[Path]) -> Tuple[Optional[Any], Optional[Path]]:
    for path in paths:
        value = load(path)
        if value is not None:
            return value, path
    return None, None

def product_id_from(project: Path) -> str:
    for path in (
        project / ".codex-walmart" / "opportunity_score.json",
        project / ".codex-walmart" / "opportunity_input.json",
        project / ".codex-walmart" / "run.json",
    ):
        value = load(path)
        if isinstance(value, dict):
            value_id = value.get("product_id") or value.get("ProductId")
            if value_id:
                return str(value_id)
    raw = project / "data" / "raw"
    if raw.is_dir():
        for path in raw.glob("product_*.json"):
            value = load(path)
            if isinstance(value, dict):
                data = value.get("Data") if isinstance(value.get("Data"), dict) else {}
                value_id = data.get("ProductId") or data.get("product_id")
                if value_id:
                    return str(value_id)
    return ""

def next_skill(module: str) -> str:
    try:
        index = CHAIN.index(module)
    except ValueError:
        return "walmart-fullchain"
    return CHAIN[index + 1] if index + 1 < len(CHAIN) else "walmart-selection"

def _base(project: Path, module: str) -> Dict[str, Any]:
    return {
        "module": module,
        "product_id": product_id_from(project),
        "project": str(project),
        "service_url": SERVICE_URL,
        "status": "CONDITIONAL",
        "summary": {},
        "artifacts": [],
        "blocking_reasons": [],
        "handoff": {},
    }

def _artifact_product_id(data: Any, keys=("product_id", "ProductId", "source_product_id", "item_id")) -> str:
    if not isinstance(data, dict):
        return ""
    for key in keys:
        value = data.get(key)
        if value not in (None, ""):
            return str(value)
    return ""

def _selection(project: Path, result: Dict[str, Any]) -> None:
    score = load(project / ".codex-walmart" / "opportunity_score.json")
    if not isinstance(score, dict):
        result["status"] = "BLOCKED"
        result["blocking_reasons"] = ["selection opportunity_score.json missing"]
        return
    artifact_id = _artifact_product_id(score)
    if not artifact_id:
        result["status"] = "BLOCKED"
        result["blocking_reasons"] = ["selection opportunity_score.json missing product_id"]
        return
    result["product_id"] = artifact_id
    decision = str(score.get("decision") or "NO_GO")
    if decision == "GO":
        missing = selection_ready(score)
        if missing:
            result["status"] = "BLOCKED"
            result["blocking_reasons"] = ["selection GO incomplete: " + "; ".join(missing)]
            return
    if decision == "GO":
        result["status"] = "READY"
    elif decision == "CONDITIONAL_GO":
        result["status"] = "CONDITIONAL"
    else:
        result["status"] = "BLOCKED"
    result["summary"] = {"decision": decision, "score": score.get("total_score"), "hard_blockers": score.get("hard_blockers", [])}
    result["artifacts"] = [".codex-walmart/opportunity_score.json"]
    if result["status"] == "BLOCKED":
        result["blocking_reasons"] = [str(x.get("gate") or x.get("reason") or x) for x in score.get("hard_blockers", [])] or [f"unsupported or blocked selection decision: {decision}"]

def _market(project: Path, result: Dict[str, Any]) -> None:
    candidates = [project / "data" / "processed" / "market.json", project / ".codex-walmart" / "market.json"]
    candidates.extend(sorted((project / "data" / "processed").glob("market_*.json")))
    market, path = first_json(candidates)
    if not isinstance(market, dict):
        result["status"] = "BLOCKED"
        result["blocking_reasons"] = ["market data missing"]
        return
    artifact_id = _artifact_product_id(market, ("product_id", "ProductId", "selected_product_id", "subject_product_id"))
    if not artifact_id:
        result["status"] = "BLOCKED"
        result["blocking_reasons"] = ["market artifact missing product_id"]
        return
    result["product_id"] = artifact_id
    missing = market_errors(market)
    if missing:
        result["status"] = "BLOCKED"
        result["blocking_reasons"] = ["market artifact invalid: " + "; ".join(missing)]
        return
    result["status"] = "READY"
    result["summary"] = {
        "sample_size": market.get("sample_size"),
        "price_band_usd": market.get("price_band_usd") or market.get("price_band_counts"),
        "top_brands": market.get("top_brands") or market.get("top_brands_by_sales"),
        "top_sellers": market.get("top_sellers"),
        "shipping": market.get("shiped_by") or market.get("fulfillment"),
        "data_gaps": market.get("data_gaps", []),
    }
    result["artifacts"] = [str(path.relative_to(project))] if path else []

def _supply(project: Path, result: Dict[str, Any]) -> None:
    sourcing = load(project / "data" / "processed" / "sourcing.json") or load(project / ".codex-walmart" / "supplier_quote.json")
    if not isinstance(sourcing, dict):
        result["status"] = "BLOCKED"
        result["blocking_reasons"] = ["supplier quote or sourcing artifact missing"]
        return
    artifact_id = _artifact_product_id(sourcing)
    if not artifact_id:
        result["status"] = "BLOCKED"
        result["blocking_reasons"] = ["sourcing artifact missing product_id"]
        return
    result["product_id"] = artifact_id
    suppliers = sourcing.get("suppliers")
    if sourcing.get("status") == "BLOCKED" or not isinstance(suppliers, list) or not suppliers:
        result["status"] = "BLOCKED"
        reasons = sourcing.get("blocking_issues") or [sourcing.get("reason")]
        result["blocking_reasons"] = [str(x) for x in reasons if x]
    else:
        complete_suppliers = []
        supplier_issues = []
        for supplier in suppliers:
            if not isinstance(supplier, dict):
                supplier_issues.append("supplier entry is not an object")
                continue
            issues = supplier_errors(supplier)
            if issues:
                supplier_issues.extend(issues)
            else:
                complete_suppliers.append(supplier)
        if not complete_suppliers:
            result["status"] = "CONDITIONAL"
            result["blocking_reasons"] = supplier_issues or ["supplier list lacks quote, MOQ, dimensions and source evidence"]
        else:
            result["status"] = "READY"
    result["summary"] = {
        "status": sourcing.get("status"),
        "supplier_count": len(suppliers) if isinstance(suppliers, list) else 0,
        "suppliers": suppliers if isinstance(suppliers, list) else [],
        "reason": sourcing.get("reason"),
    }
    result["artifacts"] = ["data/processed/sourcing.json"]

def _profit(project: Path, result: Dict[str, Any]) -> None:
    profit = load(project / ".codex-walmart" / "profit_decision.json")
    if not isinstance(profit, dict):
        result["status"] = "BLOCKED"
        result["blocking_reasons"] = ["profit_decision.json missing"]
        return
    artifact_id = _artifact_product_id(profit)
    if not artifact_id:
        result["status"] = "BLOCKED"
        result["blocking_reasons"] = ["profit artifact missing product_id"]
        return
    result["product_id"] = artifact_id
    decision = str(profit.get("decision") or profit.get("status") or "DECISION_BLOCKED")
    if decision == "GO":
        inputs = profit.get("inputs") if isinstance(profit.get("inputs"), dict) else {}
        costs = profit.get("costs") if isinstance(profit.get("costs"), dict) else {}
        price = profit.get("sale_price_usd", inputs.get("selling_price", costs.get("selling_price")))
        cost = profit.get("product_cost_usd", inputs.get("product_cost", costs.get("product_cost")))
        freight = profit.get("head_freight_usd", inputs.get("head_freight", costs.get("head_freight")))
        platform = (
            profit.get("platform_and_fulfillment_cost_usd")
            or profit.get("platform_and_fulfillment_floor_usd")
            or costs.get("total_costs")
        )
        contribution = (
            profit.get("contribution_before_cogs_and_head_freight_usd")
            or profit.get("contribution_before_cogs_usd_floor")
            or costs.get("gross_profit")
            or costs.get("net_profit")
        )
        margin = profit.get("net_margin", costs.get("net_margin"))
        if (
            not finite_number(price)
            or price <= 0
            or not finite_number(cost, minimum=0)
            or not finite_number(freight, minimum=0)
            or not finite_number(platform, minimum=0)
            or not finite_number(contribution)
            or contribution <= 0
            or (margin is not None and (not finite_number(margin) or margin <= 0))
        ):
            result["status"] = "BLOCKED"
            result["blocking_reasons"] = ["profit GO lacks valid positive price/cost/freight/platform/contribution economics"]
        else:
            result["status"] = "READY"
    else:
        result["status"] = "CONDITIONAL" if decision == "CONDITIONAL_GO" else "BLOCKED"
    result["summary"] = {
        "decision": decision,
        "sale_price_usd": profit.get("sale_price_usd"),
        "platform_and_fulfillment_cost_usd": profit.get("platform_and_fulfillment_cost_usd") or profit.get("platform_and_fulfillment_floor_usd"),
        "contribution_before_cogs_usd": profit.get("contribution_before_cogs_and_head_freight_usd") or profit.get("contribution_before_cogs_usd_floor"),
        "reason": profit.get("decision_reason") or profit.get("reason"),
    }
    result["artifacts"] = [".codex-walmart/profit_decision.json"]
    if result["status"] == "BLOCKED" and not result.get("blocking_reasons"):
        result["blocking_reasons"] = [str(result["summary"].get("reason") or decision)]

def _patent(project: Path, result: Dict[str, Any]) -> None:
    patent = load(project / ".codex-walmart" / "patent_risk.json")
    compliance = load(project / ".codex-walmart" / "compliance_decision.json")
    patent_status = str((patent or {}).get("status") or "UNAVAILABLE").upper() if isinstance(patent, dict) else "UNAVAILABLE"
    compliance_status = str((compliance or {}).get("status") or "UNKNOWN").upper() if isinstance(compliance, dict) else "UNKNOWN"
    artifact_ids = {
        _artifact_product_id(patent) if isinstance(patent, dict) else "",
        _artifact_product_id(compliance) if isinstance(compliance, dict) else "",
    } - {""}
    if len(artifact_ids) != 1:
        result["status"] = "BLOCKED"
        result["blocking_reasons"] = ["patent/compliance artifacts must identify one ProductId"]
        result["product_id"] = next(iter(artifact_ids), "")
    else:
        result["product_id"] = next(iter(artifact_ids))
    patent_missing = patent is None
    patent_invalid = patent_status not in {"GREEN", "YELLOW", "ORANGE", "RED", "BLOCKED"}
    if patent_missing:
        result["status"] = "BLOCKED"
        result["blocking_reasons"] = ["patent_risk.json missing; absence is not a no-patent finding"]
    elif patent_invalid:
        result["status"] = "BLOCKED"
        result["blocking_reasons"] = [f"unsupported patent status: {patent_status}"]
    elif compliance_status == "BLOCKED" or patent_status in {"RED", "BLOCKED"}:
        result["status"] = "BLOCKED"
        result["blocking_reasons"] = ["compliance or patent gate is BLOCKED"]
    elif patent_status in {"ORANGE", "REVIEW", "REVIEW_REQUIRED"} or compliance_status != "CLEARED":
        result["status"] = "CONDITIONAL"
        result["blocking_reasons"] = ["patent/compliance review remains open"]
    else:
        result["status"] = "READY"
    result["summary"] = {
        "patent_status": patent_status,
        "compliance_status": compliance_status,
        "candidate_count": (patent or {}).get("candidate_count") if isinstance(patent, dict) else None,
        "review_required": (patent or {}).get("review_required") if isinstance(patent, dict) else None,
        "checks": (compliance or {}).get("checks") if isinstance(compliance, dict) else None,
    }
    result["artifacts"] = [x for x in (".codex-walmart/patent_risk.json" if patent else "", ".codex-walmart/compliance_decision.json" if compliance else "") if x]

def _keywords(project: Path, result: Dict[str, Any]) -> None:
    candidates = [project / "data" / "processed" / "keyword_analysis.json", project / "data" / "processed" / "keywords.json"]
    keywords, path = first_json(candidates)
    if not isinstance(keywords, dict):
        result["status"] = "BLOCKED"
        result["blocking_reasons"] = ["keyword analysis missing"]
        return
    artifact_id = _artifact_product_id(keywords)
    if not artifact_id:
        result["status"] = "BLOCKED"
        result["blocking_reasons"] = ["keyword artifact missing product_id"]
        return
    result["product_id"] = artifact_id
    items = keywords.get("items")
    if not isinstance(items, list):
        items = []
        for key in ("core_keywords", "adjacent_high_value", "reverse_keywords"):
            if isinstance(keywords.get(key), list):
                items.extend(keywords[key])
    result["status"] = "READY" if items else "CONDITIONAL"
    result["summary"] = {
        "keyword_count": len(items),
        "top_keywords": sorted(items, key=lambda x: float(x.get("search_volume") or 0), reverse=True)[:20],
        "has_cpc": any("cpc" in item for item in items if isinstance(item, dict)),
    }
    result["artifacts"] = [str(path.relative_to(project))] if path else []

def _listing(project: Path, result: Dict[str, Any]) -> None:
    listing = load(project / "data" / "processed" / "listing_draft.json") or load(project / "data" / "processed" / "listing_strategy.json")
    if not isinstance(listing, dict):
        result["status"] = "BLOCKED"
        result["blocking_reasons"] = ["listing draft/strategy missing"]
        return
    artifact_id = _artifact_product_id(listing)
    if not artifact_id:
        result["status"] = "BLOCKED"
        result["blocking_reasons"] = ["listing artifact missing product_id"]
        return
    result["product_id"] = artifact_id
    blocked = bool(listing.get("do_not_publish")) or str(listing.get("status") or "").startswith("DRAFT_BLOCKED")
    title = listing.get("title") or listing.get("title_direction")
    features = listing.get("key_features") or listing.get("key_features_direction")
    description = listing.get("description") or listing.get("description_direction")
    if not title or not features or not description:
        blocked = True
    result["status"] = "BLOCKED" if blocked else "READY"
    result["summary"] = {
        "status": listing.get("status"),
        "title": title,
        "title_char_count": listing.get("title_char_count"),
        "key_features": features,
        "description": description,
        "blocking_issues": listing.get("blocking_issues", []),
    }
    result["artifacts"] = ["data/processed/listing_draft.json"] if (project / "data" / "processed" / "listing_draft.json").is_file() else ["data/processed/listing_strategy.json"]
    if blocked:
        missing_fields = [name for name, value in (("title", title), ("key_features", features), ("description", description)) if not value]
        result["blocking_reasons"] = [str(x) for x in listing.get("blocking_issues", [])] or ([f"listing missing: {', '.join(missing_fields)}"] if missing_fields else ["listing is marked do-not-publish"])

def _image(project: Path, result: Dict[str, Any]) -> None:
    prompts = load(project / ".codex-walmart" / "image_prompts.json") or load(project / "data" / "processed" / "image_prompts.json")
    listing = load(project / "data" / "processed" / "listing_strategy.json") or load(project / "data" / "processed" / "listing_draft.json")
    if prompts is None:
        result["status"] = "CONDITIONAL"
        result["blocking_reasons"] = ["no generated image prompt artifact"]
    else:
        artifact_id = _artifact_product_id(prompts)
        issues = prompt_errors(prompts)
        if issues:
            result["status"] = "BLOCKED"
            result["blocking_reasons"] = issues
        else:
            result["status"] = "READY"
            result["product_id"] = artifact_id
    result["summary"] = {
        "prompt_artifact": bool(prompts),
        "visual_direction": (listing or {}).get("visual_direction") if isinstance(listing, dict) else None,
        "rich_media": (listing or {}).get("rich_media") if isinstance(listing, dict) else None,
    }
    result["artifacts"] = [x for x in (".codex-walmart/image_prompts.json" if prompts else "", "data/processed/listing_strategy.json" if isinstance(listing, dict) else "") if x]

def _ads(project: Path, result: Dict[str, Any]) -> None:
    keywords, path = first_json([project / "data" / "processed" / "keyword_analysis.json", project / "data" / "processed" / "keywords.json"])
    ad_report, ad_path = first_json([project / ".codex-walmart" / "ad_report.json", project / "data" / "processed" / "ad_report.json"])
    report_has_evidence = isinstance(ad_report, dict) and bool(ad_report) and all(
        key in ad_report for key in ("source", "captured_at")
    )
    items = keywords.get("items", []) if isinstance(keywords, dict) else []
    if not items and isinstance(keywords, dict):
        for key in ("core_keywords", "adjacent_high_value", "reverse_keywords"):
            if isinstance(keywords.get(key), list):
                items.extend(keywords[key])
    ranked = []
    for item in items:
        if not isinstance(item, dict):
            continue
        volume = float(item.get("search_volume") or 0)
        count = float(item.get("product_count") or 1)
        ranked.append(
            {
                "keyword": item.get("keyword"),
                "search_volume": volume or None,
                "product_count": count or None,
                "relative_priority": round(math.log1p(max(volume, 0)) - math.log1p(max(count, 1)), 3),
            }
        )
    ranked.sort(key=lambda x: x["relative_priority"], reverse=True)
    result["status"] = "READY" if report_has_evidence else "CONDITIONAL"
    result["summary"] = {
        "has_real_ad_report": report_has_evidence,
        "decision_scope": "keyword_relative_priority_only",
        "needs_real_ad_report": not report_has_evidence,
        "top_relative_priorities": ranked[:20],
        "cpc_used": False,
        "accepted_metrics": ["search_volume", "product_count", "ad_report_if_available"],
    }
    result["artifacts"] = [str(path.relative_to(project))] if path else []
    if ad_path:
        result["artifacts"].append(str(ad_path.relative_to(project)))
    if isinstance(ad_report, dict):
        report_id = _artifact_product_id(ad_report)
        if report_id:
            result["product_id"] = report_id
    if not report_has_evidence:
        result["blocking_reasons"] = ["real Walmart ad report unavailable or incomplete; numeric bid/ACOS/ROAS output blocked"]

def _voc(project: Path, result: Dict[str, Any]) -> None:
    review = load(project / ".codex-walmart" / "review_voc.json") or load(project / "data" / "processed" / "review_voc.json")
    social = load(project / ".codex-walmart" / "social_voc.json")
    if not review and not social:
        result["status"] = "CONDITIONAL"
        result["blocking_reasons"] = ["VOC and monitor artifacts missing"]
    else:
        issues = []
        for label, artifact in (("review_voc", review), ("social_voc", social)):
            if isinstance(artifact, dict):
                issues.extend(f"{label}: {issue}" for issue in voc_errors(artifact))
        if issues:
            result["status"] = "CONDITIONAL"
            result["blocking_reasons"] = issues
        else:
            result["status"] = "READY"
            artifact_id = _artifact_product_id(review) if isinstance(review, dict) else ""
            artifact_id = artifact_id or (_artifact_product_id(social) if isinstance(social, dict) else "")
            result["product_id"] = artifact_id
    result["summary"] = {
        "review_themes": review.get("themes") if isinstance(review, dict) else None,
        "pain_points": social.get("pain_points") if isinstance(social, dict) else None,
        "public_availability": "public PDP signal only; exact warehouse quantity unavailable",
    }
    result["artifacts"] = [x for x in (".codex-walmart/review_voc.json" if review else "", ".codex-walmart/social_voc.json" if social else "") if x]

BUILDERS = {
    "walmart-selection": _selection,
    "walmart-market-analysis": _market,
    "walmart-supply-chain": _supply,
    "walmart-profit-calc": _profit,
    "walmart-patent-risk": _patent,
    "walmart-keywords": _keywords,
    "walmart-listing-creator": _listing,
    "walmart-image-creator": _image,
    "walmart-ad-planning": _ads,
    "walmart-voc-monitor": _voc,
}

def build(project: Path, module: Optional[str] = None) -> Dict[str, Any]:
    module = module or Path(__file__).resolve().parents[1].name
    result = _base(project, module)
    builder = BUILDERS.get(module)
    if builder is None:
        result["blocking_reasons"] = [f"unsupported module: {module}"]
    else:
        builder(project, result)
    result["handoff"] = {
        "from_skill": module,
        "to_skill": next_skill(module),
        "product_id": result["product_id"],
        "category": "",
        "node_id": "",
        "status": result["status"],
        "artifacts": result["artifacts"],
        "evidence": result["artifacts"],
        "blocking_reasons": result["blocking_reasons"],
        "next_action": "continue to next module" if result["status"] != "BLOCKED" else "return to upstream module",
    }
    return result

def main(module: Optional[str] = None) -> int:
    parser = argparse.ArgumentParser(description="Build a deterministic Walmart stage result")
    parser.add_argument("--module", default=module)
    parser.add_argument("--project", required=True)
    parser.add_argument("--output")
    args = parser.parse_args()
    if not args.module:
        print(json.dumps({"ok": False, "errors": ["module is required"]}, ensure_ascii=False, indent=2))
        return 2
    project = Path(args.project).expanduser().resolve()
    if not project.is_dir():
        print(json.dumps({"ok": False, "errors": ["project not found"]}, ensure_ascii=False, indent=2))
        return 2
    result = build(project, args.module)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        out = Path(args.output).expanduser().resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())