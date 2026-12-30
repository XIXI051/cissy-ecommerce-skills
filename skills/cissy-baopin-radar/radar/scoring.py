import math
import statistics
from typing import Any, Dict, Iterable, List, Optional

from .models import MarketProduct, MarketSummary, SupplyProduct

def _median(values: Iterable[Optional[float]]) -> Optional[float]:
    cleaned = [float(value) for value in values if value is not None and float(value) >= 0]
    return round(statistics.median(cleaned), 2) if cleaned else None

def compute_market_summary(products: List[MarketProduct]) -> Optional[MarketSummary]:
    if not products:
        return None
    sales = [max(0, product.monthly_sales or 0) for product in products]
    total_sales = sum(sales)
    sorted_sales = sorted(sales, reverse=True)

    def share(count: int) -> Optional[float]:
        if total_sales <= 0:
            return None
        return round(sum(sorted_sales[:count]) / total_sales * 100.0, 2)

    ratings = [product.rating for product in products if product.rating is not None]
    weights = [product.weight_kg for product in products if product.weight_kg is not None]
    dimensions = [
        product.package_size_cm[:3]
        for product in products
        if product.package_size_cm and len(product.package_size_cm) >= 3
    ]
    median_dimensions = None
    if dimensions:
        median_dimensions = [round(statistics.median(values), 2) for values in zip(*dimensions)]
    samples = []
    for product in sorted(products, key=lambda item: item.monthly_sales or 0, reverse=True)[:5]:
        samples.append({
            "asin": product.asin,
            "title": product.title,
            "url": product.url,
            "image_url": product.image_url,
            "price_usd": product.sale_price_usd,
            "monthly_sales": product.monthly_sales,
            "rating": product.rating,
            "reviews_count": product.reviews_count,
        })
    return MarketSummary(
        product_count=len(products),
        total_monthly_sales=total_sales,
        median_price_usd=_median(product.price_usd for product in products),
        median_sale_price_usd=_median(product.sale_price_usd for product in products),
        median_reviews=_median(product.reviews_count for product in products),
        avg_rating=round(sum(ratings) / len(ratings), 2) if ratings else None,
        median_fba_fee_usd=_median(product.fba_fee_usd for product in products),
        top3_sales_share_pct=share(3),
        top10_sales_share_pct=share(10),
        sample_products=samples,
        median_weight_kg=round(statistics.median(weights), 3) if weights else None,
        median_package_size_cm=median_dimensions,
    )

def calculate_profit(
    market_price_usd: Optional[float],
    supply_price_cny: Optional[float],
    exchange_rate: float,
    first_leg_cost_usd: float,
    fba_fee_usd: Optional[float] = None,
    referral_rate: float = 0.15,
) -> Optional[Dict[str, Any]]:
    if market_price_usd is None or supply_price_cny is None or exchange_rate <= 0:
        return None
    product_cost_usd = supply_price_cny / exchange_rate
    referral_fee = market_price_usd * referral_rate
    fba_fee = fba_fee_usd if fba_fee_usd is not None else 0.0
    net_profit = market_price_usd - product_cost_usd - first_leg_cost_usd - referral_fee - fba_fee
    margin = net_profit / market_price_usd * 100.0 if market_price_usd > 0 else None
    return {
        "is_estimate": True,
        "sale_price_usd": round(market_price_usd, 2),
        "supply_price_cny": round(supply_price_cny, 2),
        "exchange_rate": exchange_rate,
        "product_cost_usd": round(product_cost_usd, 2),
        "first_leg_cost_usd": round(first_leg_cost_usd, 2),
        "estimated_referral_fee_usd": round(referral_fee, 2),
        "fba_fee_usd": round(fba_fee, 2),
        "estimated_net_profit_usd": round(net_profit, 2),
        "estimated_net_margin_pct": round(margin, 2) if margin is not None else None,
        "note": "估算值：未计广告、退货、仓储、汇损和税费，需按实际报价复核。",
    }

def calculate_profit_scenarios(
    market_price_usd: Optional[float],
    supply_price_cny: Optional[float],
    exchange_rate: float,
    first_leg_cost_usd: float,
    fba_fee_usd: Optional[float] = None,
    referral_rate: float = 0.15,
    ad_rate: float = 0.15,
    return_rate: float = 0.05,
    storage_rate: float = 0.02,
    tariff_rate: float = 0.10,
    fx_buffer_rate: float = 0.03,
) -> Optional[Dict[str, Any]]:
    if market_price_usd is None or supply_price_cny is None or market_price_usd <= 0 or exchange_rate <= 0:
        return None
    product_cost = supply_price_cny / exchange_rate
    fba_fee = fba_fee_usd if fba_fee_usd is not None else 0.0
    landed_without_tariff = product_cost + first_leg_cost_usd
    referral_fee = market_price_usd * referral_rate

    def scenario(label: str, ad_mult: float, return_mult: float, storage_mult: float, tariff_mult: float, fx_add: float) -> Dict[str, Any]:
        ad = market_price_usd * max(0.0, ad_rate * ad_mult)
        returns = (landed_without_tariff + referral_fee + fba_fee) * max(0.0, return_rate * return_mult)
        storage = landed_without_tariff * max(0.0, storage_rate * storage_mult)
        tariff = landed_without_tariff * max(0.0, tariff_rate * tariff_mult)
        fx_cost = landed_without_tariff * max(0.0, fx_buffer_rate + fx_add)
        net = market_price_usd - landed_without_tariff - referral_fee - fba_fee - ad - returns - storage - tariff - fx_cost
        return {
            "label": label,
            "assumptions": {
                "ad_rate": round(ad_rate * ad_mult, 4),
                "return_rate": round(return_rate * return_mult, 4),
                "storage_rate": round(storage_rate * storage_mult, 4),
                "tariff_rate": round(tariff_rate * tariff_mult, 4),
                "fx_buffer_rate": round(max(0.0, fx_buffer_rate + fx_add), 4),
            },
            "estimated_ad_cost_usd": round(ad, 2),
            "estimated_return_loss_usd": round(returns, 2),
            "estimated_storage_cost_usd": round(storage, 2),
            "estimated_tariff_usd": round(tariff, 2),
            "estimated_fx_buffer_usd": round(fx_cost, 2),
            "estimated_net_profit_usd": round(net, 2),
            "estimated_net_margin_pct": round(net / market_price_usd * 100.0, 2),
        }

    scenarios = {
        "conservative": scenario("保守", 1.35, 1.60, 1.50, 1.25, 0.03),
        "base": scenario("基准", 1.0, 1.0, 1.0, 1.0, 0.0),
        "optimistic": scenario("乐观", 0.70, 0.50, 0.50, 0.70, -0.02),
    }
    base = scenarios["base"]
    return {
        "is_estimate": True,
        "sale_price_usd": round(market_price_usd, 2),
        "supply_price_cny": round(supply_price_cny, 2),
        "exchange_rate": exchange_rate,
        "product_cost_usd": round(product_cost, 2),
        "first_leg_cost_usd": round(first_leg_cost_usd, 2),
        "estimated_referral_fee_usd": round(referral_fee, 2),
        "fba_fee_usd": round(fba_fee, 2),
        "estimated_net_profit_usd": base["estimated_net_profit_usd"],
        "estimated_net_margin_pct": base["estimated_net_margin_pct"],
        "decision_margin_pct": scenarios["conservative"]["estimated_net_margin_pct"],
        "scenarios": scenarios,
        "note": "三档利润均为估算，未计固定团队成本、长期仓储、资金占用和不可预见退货；正式采购前必须用真实报价替换假设。",
    }

def _demand_score(summary: MarketSummary) -> float:
    sales = max(0, summary.total_monthly_sales)
    if sales <= 0:
        return 0.0
    ratio = math.log10(1 + sales) / math.log10(1 + 1000000)
    return round(min(25.0, max(0.0, ratio * 25.0)), 2)

def _competition_score(summary: MarketSummary) -> float:
    reviews = summary.median_reviews
    if reviews is None:
        base = 6.0
    elif reviews <= 100:
        base = 18.0
    elif reviews <= 500:
        base = 14.0
    elif reviews <= 2000:
        base = 10.0
    elif reviews <= 10000:
        base = 6.0
    else:
        base = 2.0
    top10 = summary.top10_sales_share_pct
    if top10 is not None and top10 >= 90:
        base -= 4.0
    elif top10 is not None and top10 >= 75:
        base -= 2.0
    return round(max(0.0, base), 2)

def _supply_score(candidate: SupplyProduct, candidate_count: int) -> float:
    availability = min(6.0, math.log2(1 + max(0, candidate_count)) * 3.0)
    service = min(6.0, max(0.0, (candidate.service_score or 0.0) / 5.0 * 6.0))
    repurchase = min(4.0, max(0.0, (candidate.repurchase_rate or 0.0) / 100.0 * 4.0))
    dropship = 1.5 if candidate.drop_shipping else 0.0
    moq = 1.5 if candidate.min_order_quantity is not None and candidate.min_order_quantity <= 10 else 0.5 if candidate.min_order_quantity is not None else 0.0
    stock = 1.0 if (candidate.variation_stock or candidate.stock_count or 0) > 0 else 0.0
    return round(min(20.0, availability + service + repurchase + dropship + moq + stock), 2)

def _profit_score(profit: Optional[Dict[str, Any]]) -> float:
    if not profit or profit.get("estimated_net_margin_pct") is None:
        return 0.0
    margin = profit["estimated_net_margin_pct"]
    if margin >= 50:
        return 20.0
    if margin >= 35:
        return 16.0
    if margin >= 25:
        return 12.0
    if margin >= 15:
        return 8.0
    if margin >= 5:
        return 4.0
    return 0.0

def _differentiation_score(candidate: SupplyProduct) -> float:
    score = 0.0
    tags = set(candidate.seller_identities + candidate.offer_identities)
    if any(tag in {"超级工厂", "深度认证", "实力商家", "Power Seller", "Super Factory"} for tag in tags):
        score += 3.0
    if (candidate.sku_count or 0) >= 5:
        score += 2.0
    if (candidate.review_count or 0) >= 10:
        score += 1.5
    if candidate.variation_price_min_cny is not None and candidate.variation_price_max_cny is not None:
        if candidate.variation_price_min_cny != candidate.variation_price_max_cny:
            score += 1.5
    if (candidate.sales_30d or 0) >= 100:
        score += 2.0
    return round(min(10.0, score), 2)

def score_opportunity(
    keyword: str,
    market_keyword: str,
    category: str,
    market_summary: Optional[MarketSummary],
    supply_candidates: List[SupplyProduct],
    profit: Optional[Dict[str, Any]],
    completeness: float,
) -> Dict[str, Any]:
    best_supply = supply_candidates[0] if supply_candidates else None
    if market_summary is None or best_supply is None:
        return {
            "keyword": keyword,
            "market_keyword": market_keyword,
            "category": category,
            "score": None,
            "confidence": "low",
            "score_breakdown": {
                "demand": 0.0,
                "competition": 0.0,
                "supply_chain": 0.0,
                "profit": 0.0,
                "differentiation": 0.0,
                "completeness": round(min(5.0, max(0.0, completeness) * 5.0), 2),
            },
            "market_summary": market_summary.to_dict() if market_summary else None,
            "profit": profit,
            "supply_candidates": [candidate.to_dict() for candidate in supply_candidates],
        }

    breakdown = {
        "demand": _demand_score(market_summary),
        "competition": _competition_score(market_summary),
        "supply_chain": _supply_score(best_supply, len(supply_candidates)),
        "profit": _profit_score(profit),
        "differentiation": _differentiation_score(best_supply),
        "completeness": round(min(5.0, max(0.0, completeness) * 5.0), 2),
    }
    if completeness >= 0.9 and market_summary.product_count >= 20 and len(supply_candidates) >= 2:
        confidence = "high"
    elif completeness >= 0.65 and market_summary.product_count >= 3 and supply_candidates:
        confidence = "medium"
    else:
        confidence = "low"
    return {
        "keyword": keyword,
        "market_keyword": market_keyword,
        "category": category,
        "score": round(sum(breakdown.values()), 2),
        "confidence": confidence,
        "score_breakdown": breakdown,
        "market_summary": market_summary.to_dict(),
        "profit": profit,
        "supply_candidates": [candidate.to_dict() for candidate in supply_candidates],
        "score_note": "100分制规则评分（非平台官方评分）；缺失数据只降低置信度，不补分。",
    }

def score_supply_candidate(candidate: SupplyProduct) -> float:
    score = _supply_score(candidate, 1) / 20.0 * 70.0
    score += _differentiation_score(candidate) / 10.0 * 20.0
    if (candidate.sales_30d or 0) > 0:
        score += min(10.0, math.log10(1 + candidate.sales_30d) * 4.0)
    return round(min(100.0, score), 2)
