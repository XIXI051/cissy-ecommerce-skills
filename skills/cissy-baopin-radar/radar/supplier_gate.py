import math
import re
from typing import Any, Dict, List, Optional, Tuple

from .models import SupplyProduct

def _finite(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None

def _strict_bool(value: Any) -> Optional[bool]:
    if isinstance(value, bool):
        return value
    if value in (1, 1.0):
        return True
    if value in (0, 0.0):
        return False
    text = str(value or "").strip().lower()
    if text in {"true", "yes", "y", "1", "是", "支持", "有"}:
        return True
    if text in {"false", "no", "n", "0", "否", "不支持", "无", "没有"}:
        return False
    return None

def _terms(value: Any) -> List[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value or "").strip()
    return [item.strip() for item in re.split(r"[|,，]", text) if item.strip()]

MATERIAL_TERMS = [
    "TPE", "NBR", "PVC", "PU", "EVA", "硅胶", "不锈钢", "竹", "木", "棉",
    "记忆棉", "尼龙", "涤纶", "羊毛", "塑料", "玻璃", "陶瓷", "铝", "碳钢",
]
FEATURE_TERMS = [
    "non-slip", "anti-slip", "防滑", "waterproof", "防水", "portable", "便携",
    "foldable", "折叠", "insulated", "保温", "wireless", "无线", "rechargeable",
    "充电", "adjustable", "可调", "breathable", "透气", "washable", "可洗", "stackable", "可叠",
]
FEATURE_ALIASES = {
    "non-slip": ["non-slip", "anti-slip", "防滑"],
    "waterproof": ["waterproof", "防水"],
    "portable": ["portable", "便携"],
    "foldable": ["foldable", "折叠"],
    "insulated": ["insulated", "保温"],
    "wireless": ["wireless", "无线"],
    "rechargeable": ["rechargeable", "充电"],
    "adjustable": ["adjustable", "可调"],
    "breathable": ["breathable", "透气"],
    "washable": ["washable", "可洗"],
    "stackable": ["stackable", "可叠"],
}

def extract_common_material_terms(titles: List[str]) -> List[str]:
    return _common_terms(titles, MATERIAL_TERMS)

def extract_common_feature_terms(titles: List[str]) -> List[str]:
    if not titles:
        return []
    threshold = max(1, int(len(titles) * 0.3 + 0.999))
    found = []
    for canonical, aliases in FEATURE_ALIASES.items():
        count = sum(1 for title in titles if any(alias.casefold() in str(title).casefold() for alias in aliases))
        if count >= threshold:
            found.append(canonical)
    return found

def _common_terms(titles: List[str], vocabulary: List[str]) -> List[str]:
    if not titles:
        return []
    threshold = max(1, int(len(titles) * 0.3 + 0.999))
    found = []
    for term in vocabulary:
        count = sum(1 for title in titles if term.casefold() in str(title).casefold())
        if count >= threshold:
            found.append(term)
    return found

def extract_pack_count(text: Any) -> Optional[int]:
    value = str(text or "")
    patterns = [
        r"(\d+)\s*[- ]?pack\b",
        r"(\d+)\s*(?:件套|件装|个装|只装|支装)",
        r"(?:套装|组合)\s*(\d+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, value, flags=re.IGNORECASE)
        if match:
            number = int(match.group(1))
            if number > 0:
                return number
    return None

def _requirement(value: Any) -> Tuple[Any, Optional[float]]:
    if isinstance(value, dict):
        return value.get("value"), _finite(value.get("tolerance"))
    return value, None

def score_supplier(candidate: SupplyProduct, market_price_usd: Optional[float], exchange_rate: float) -> Dict[str, Any]:
    missing = []
    price_ratio = None
    if market_price_usd and market_price_usd > 0 and candidate.price_cny is not None and exchange_rate > 0:
        price_ratio = candidate.price_cny / exchange_rate / market_price_usd
        price_score = max(0.0, min(100.0, (1.0 - price_ratio) * 100.0))
    else:
        price_score = 0.0
        missing.append("price_or_market_price")

    tags = set(candidate.seller_identities + candidate.offer_identities)
    if any(tag in tags for tag in {"超级工厂", "Super Factory"}) and any(tag in tags for tag in {"深度认证", "Deep-certified"}):
        qualification_score = 100.0
    elif any(tag in tags for tag in {"超级工厂", "Super Factory"}):
        qualification_score = 80.0
    elif any(tag in tags for tag in {"实力商家", "Power Seller"}):
        qualification_score = 60.0
    else:
        qualification_score = 40.0
    if any(tag in tags for tag in {"超级工厂", "Super Factory"}) and any(tag in tags for tag in {"深度认证", "Deep-certified"}):
        authenticity_status = "factory_tagged"
    elif any(tag in tags for tag in {"深度认证", "Deep-certified", "实力商家", "Power Seller"}):
        authenticity_status = "certified_supplier"
    elif any(tag in tags for tag in {"诚信通", "一件代发"}):
        authenticity_status = "platform_lead"
    else:
        authenticity_status = "unknown"

    if candidate.service_score is not None:
        service_score = max(0.0, min(100.0, candidate.service_score / 5.0 * 100.0))
    else:
        service_score = 0.0
        missing.append("service_score")

    sales = max(0, candidate.sales_30d or 0)
    repurchase = max(0.0, candidate.repurchase_rate or 0.0)
    stock = max(0, candidate.variation_stock or candidate.stock_count or 0)
    stability_score = min(100.0, min(30.0, sales / 10.0) + min(40.0, repurchase) + min(30.0, stock / 10000.0))
    if candidate.sales_30d is None:
        missing.append("sales_30d")
    if candidate.repurchase_rate is None:
        missing.append("repurchase_rate")
    if candidate.stock_count is None and candidate.variation_stock <= 0:
        missing.append("stock")

    shipping = candidate.shipping_time or ""
    if "24" in shipping:
        shipping_score = 100.0
    elif "48" in shipping:
        shipping_score = 70.0
    else:
        shipping_score = 40.0
        missing.append("shipping_time")

    dropship_score = 100.0 if candidate.drop_shipping else 0.0
    breakdown = {
        "price": round(price_score, 2),
        "qualification": round(qualification_score, 2),
        "service": round(service_score, 2),
        "stability": round(stability_score, 2),
        "shipping": round(shipping_score, 2),
        "drop_shipping": round(dropship_score, 2),
    }
    total = (
        price_score * 0.30 + qualification_score * 0.20 + service_score * 0.15
        + stability_score * 0.15 + shipping_score * 0.10 + dropship_score * 0.10
    )
    return {
        "score": round(total, 2),
        "breakdown": breakdown,
        "price_ratio": round(price_ratio, 4) if price_ratio is not None else None,
        "missing_fields": sorted(set(missing)),
        "is_lead_score_only": True,
        "authenticity": {
            "status": authenticity_status,
            "evidence_tags": sorted(tags),
            "verified": False,
            "note": "平台标签不等于工厂/贸易商主体核验，仍需营业执照、审厂与交易凭证。",
        },
        "note": "供应商分只衡量线索质量；进入利润决策前必须通过目标规格合格门。",
    }

def qualify_supplier(profile: Optional[Dict[str, Any]], candidate: SupplyProduct) -> Dict[str, Any]:
    if not profile or not isinstance(profile.get("required"), dict) or not profile["required"]:
        return {
            "status": "LEAD_ONLY",
            "qualified_for_profit_calc": False,
            "checks": [],
            "blocking_count": 1,
            "missing": ["target_spec_profile"],
            "note": "未配置目标规格，只能作为货源线索。",
        }

    evidence = (profile.get("candidate_evidence") or {}).get(candidate.product_id, {})
    auto_facts = {
        "weight_kg": candidate.variation_weight_kg,
        "moq": candidate.min_order_quantity,
        "service_score": candidate.service_score,
        "sales_30d": candidate.sales_30d,
        "repurchase_rate": candidate.repurchase_rate,
        "stock": candidate.variation_stock or candidate.stock_count,
        "drop_shipping": candidate.drop_shipping,
        "title": candidate.title,
        "text": candidate.title,
        "pack_count": evidence.get("pack_count", extract_pack_count(candidate.title)),
        "dimensions_cm": evidence.get("dimensions_cm", candidate.variation_dimensions_cm),
    }
    facts = dict(auto_facts)
    facts.update(evidence)
    checks = []
    missing = []

    def add(field: str, status: str, target: Any, actual: Any, note: str = "") -> None:
        checks.append({"field": field, "status": status, "target": target, "candidate": actual, "note": note})
        if status == "UNKNOWN":
            missing.append(field)

    for field, raw_requirement in profile["required"].items():
        target, tolerance = _requirement(raw_requirement)
        actual = facts.get(field)
        if field == "moq_max":
            actual_value = _finite(facts.get("moq"))
            target_value = _finite(target)
            if actual_value is None or target_value is None:
                add(field, "UNKNOWN", target, actual_value, "MOQ missing or invalid")
            else:
                add(field, "PASS" if actual_value <= target_value else "FAIL", target_value, actual_value)
        elif field in {"service_score_min", "sales_30d_min", "repurchase_rate_min"}:
            source_field = field.replace("_min", "")
            actual_value = _finite(facts.get(source_field))
            target_value = _finite(target)
            if actual_value is None or target_value is None:
                add(field, "UNKNOWN", target, actual_value, "value missing or invalid")
            else:
                add(field, "PASS" if actual_value >= target_value else "FAIL", target_value, actual_value)
        elif field == "weight_kg":
            actual_value = _finite(actual)
            target_value = _finite(target)
            tol = tolerance if tolerance is not None and tolerance >= 0 else 0.1
            if actual_value is None or target_value is None:
                add(field, "UNKNOWN", target_value, actual_value, "weight missing or invalid")
            else:
                add(field, "PASS" if abs(actual_value - target_value) <= tol else "FAIL", target_value, actual_value, "tolerance=%s" % tol)
        elif field == "dimensions_cm":
            if not isinstance(actual, list) or not isinstance(target, list) or len(actual) != len(target):
                add(field, "UNKNOWN", target, actual, "dimensions missing")
            else:
                tol = tolerance if tolerance is not None and tolerance >= 0 else 0.5
                try:
                    ok = all(abs(float(a) - float(b)) <= tol for a, b in zip(actual, target))
                    add(field, "PASS" if ok else "FAIL", target, actual, "tolerance=%s" % tol)
                except (TypeError, ValueError):
                    add(field, "UNKNOWN", target, actual, "dimensions invalid")
        elif field in {"sku_name_contains", "material_contains"}:
            required_terms = _terms(target)
            text = str(actual or facts.get("text") or "").casefold()
            if not required_terms or not text:
                add(field, "UNKNOWN", required_terms, actual, "text missing")
            else:
                missing_terms = [term for term in required_terms if term.casefold() not in text]
                add(field, "PASS" if not missing_terms else "FAIL", required_terms, actual, "missing_terms=%s" % missing_terms)
        elif field in {"material_any_of", "function_any_of", "scene_any_of"}:
            required_terms = _terms(target)
            text = str(facts.get("text") or "").casefold()
            if not required_terms or not text:
                add(field, "UNKNOWN", required_terms, actual, "text missing")
            else:
                matched = []
                for term in required_terms:
                    aliases = FEATURE_ALIASES.get(term, [term]) if field == "function_any_of" else [term]
                    if any(alias.casefold() in text for alias in aliases):
                        matched.append(term)
                add(field, "PASS" if matched else "FAIL", required_terms, text, "matched_terms=%s" % matched)
        elif field == "drop_shipping":
            actual_bool = _strict_bool(actual)
            target_bool = _strict_bool(target)
            if actual_bool is None or target_bool is None:
                add(field, "UNKNOWN", target_bool, actual, "ambiguous boolean")
            else:
                add(field, "PASS" if actual_bool == target_bool else "FAIL", target_bool, actual_bool)
        elif field == "pack_count":
            actual_num = _finite(actual)
            target_num = _finite(target)
            if actual_num is None or target_num is None or not actual_num.is_integer() or not target_num.is_integer():
                add(field, "UNKNOWN", target, actual, "pack_count invalid")
            else:
                add(field, "PASS" if int(actual_num) == int(target_num) else "FAIL", int(target_num), int(actual_num))
        else:
            if actual in (None, "", []):
                add(field, "UNKNOWN", target, actual, "value missing")
            else:
                add(field, "PASS" if actual == target else "FAIL", target, actual)

    blocking = [check for check in checks if check["status"] != "PASS"]
    if any(check["status"] == "FAIL" for check in checks):
        status = "NOT_QUALIFIED"
    elif blocking:
        status = "LEAD_ONLY"
    else:
        status = "QUALIFIED_FOR_PROFIT"
    return {
        "status": status,
        "qualified_for_profit_calc": status == "QUALIFIED_FOR_PROFIT",
        "checks": checks,
        "blocking_count": len(blocking),
        "missing": sorted(set(missing)),
        "profile_source": profile.get("_source", "configured"),
        "note": "合格仍不代表完成样品、质检、审厂和真实报价确认。",
    }
