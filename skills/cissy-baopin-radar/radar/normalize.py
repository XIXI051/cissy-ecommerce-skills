import csv
import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import urlparse

from .models import KeywordSpec, MarketProduct, SupplyProduct

AMAZON_HOSTS = {
    1: "www.amazon.com",
    2: "www.amazon.co.uk",
    3: "www.amazon.de",
    4: "www.amazon.fr",
    6: "www.amazon.ca",
    7: "www.amazon.co.jp",
    8: "www.amazon.es",
    9: "www.amazon.it",
    10: "www.amazon.com.mx",
    11: "www.amazon.ae",
    12: "www.amazon.com.au",
    13: "www.amazon.com.br",
    14: "www.amazon.sa",
}

def _normalized_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value).lower())

def get_value(mapping: Any, *names: str, default: Any = None) -> Any:
    if not isinstance(mapping, dict):
        return default
    for name in names:
        wanted = _normalized_key(name)
        for key, value in mapping.items():
            if _normalized_key(key) == wanted:
                return value
    return default

def to_float(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", "")
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    return float(match.group(0)) if match else None

def to_int(value: Any) -> Optional[int]:
    number = to_float(value)
    return int(number) if number is not None else None

def positive_int(value: Any) -> Optional[int]:
    number = to_int(value)
    return number if number is not None and number > 0 else None

def positive_float(value: Any) -> Optional[float]:
    number = to_float(value)
    return number if number is not None and number > 0 else None

def to_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    return str(value).strip().lower() in {"true", "1", "yes", "y", "是"}

def safe_product_url(url: Any, source: str, product_id: str, domain: int = 1) -> Optional[str]:
    text = str(url or "").strip()
    if text:
        parsed = urlparse(text)
        if parsed.scheme == "https":
            host = (parsed.hostname or "").lower()
            if source == "1688" and host == "detail.1688.com" and "/offer/" in parsed.path:
                return text
            expected_amazon_host = AMAZON_HOSTS.get(domain, "www.amazon.com")
            if source == "amazon" and host in {expected_amazon_host, expected_amazon_host.removeprefix("www.")}:
                return text

    product_id = str(product_id or "").strip()
    if source == "1688" and product_id.isdigit():
        return "https://detail.1688.com/offer/%s.html" % product_id
    if source == "amazon" and re.fullmatch(r"[A-Z0-9]{10}", product_id):
        host = AMAZON_HOSTS.get(domain, "www.amazon.com")
        return "https://%s/dp/%s" % (host, product_id)
    return None

def safe_image_url(url: Any) -> Optional[str]:
    text = str(url or "").strip()
    if not text:
        return None
    parsed = urlparse(text)
    if parsed.scheme == "https" and parsed.hostname:
        return text
    return None

def split_terms(value: Any) -> List[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if value is None:
        return []
    return [item.strip() for item in str(value).split("|") if item.strip()]

def _canonical_text(value: Any) -> str:
    text = str(value or "").casefold()
    tokens = re.findall(r"[a-z0-9]+|[\u3400-\u9fff]+", text)
    return " ".join(tokens)

def is_relevant(text: Any, include_terms: List[str], exclude_terms: Optional[List[str]] = None) -> bool:
    canonical = _canonical_text(text)
    if not canonical:
        return False
    includes = [_canonical_text(term) for term in include_terms if _canonical_text(term)]
    if includes and not any(term in canonical for term in includes):
        return False
    excludes = [_canonical_text(term) for term in (exclude_terms or []) if _canonical_text(term)]
    if any(term in canonical for term in excludes):
        return False
    return True

def _string_list(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]

def _service_detail(value: Any) -> List[Dict[str, Any]]:
    value = _json_list(value)
    if not isinstance(value, list):
        return []
    result = []
    for item in value:
        if not isinstance(item, dict):
            continue
        result.append({
            "title": str(get_value(item, "Title", "title", default="")).strip(),
            "score": to_float(get_value(item, "Score", "score")),
        })
    return result

def _wholesale_tiers(value: Any) -> List[Dict[str, Any]]:
    value = _json_list(value)
    if not isinstance(value, list):
        return []
    result = []
    for item in value:
        if not isinstance(item, dict):
            continue
        result.append({
            "price": to_float(get_value(item, "Price", "price")),
            "purchase_quantity": str(get_value(item, "PurchaseQuantity", "purchaseQuantity", "purchase_quantity", default="")).strip(),
        })
    return result

def _json_list(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    text = value.strip()
    if not text:
        return []
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return []
    return parsed if isinstance(parsed, list) else []

def _quantity_number(value: Any) -> Optional[int]:
    match = re.search(r"\d+", str(value or ""))
    return int(match.group(0)) if match else None

def normalize_supply_product(raw: Dict[str, Any], matched_keywords: Optional[List[str]] = None) -> SupplyProduct:
    product_id = str(get_value(raw, "ProductId", "product_id", "productId", default="") or "").strip()
    title = str(get_value(raw, "Title", "title", default="") or "").strip()
    price = to_float(get_value(raw, "Price", "price"))
    tiers = _wholesale_tiers(get_value(raw, "WholesalePriceRange", "wholesale_price_range", "wholesalePriceRange"))
    if price is None or price <= 0:
        price = next((tier["price"] for tier in tiers if tier.get("price") is not None and tier["price"] > 0), None)
    min_order = to_int(get_value(raw, "MinOrderQuantity", "min_order_quantity", "minOrderQuantity"))
    if min_order is None and tiers:
        min_order = _quantity_number(tiers[0].get("purchase_quantity"))
    return SupplyProduct(
        product_id=product_id,
        title=title,
        url=safe_product_url(get_value(raw, "Url", "url", "URL"), "1688", product_id),
        image_url=safe_image_url(get_value(raw, "Photo", "photo", "ImageUrl", "image_url")),
        store_name=str(get_value(raw, "StoreName", "store_name", "storeName", default="") or "").strip(),
        price_cny=price,
        sales_30d=to_int(get_value(raw, "SalesOf30d", "sales_of_30d", "sales30d")),
        service_score=positive_float(get_value(raw, "ServiceScore", "service_score", "serviceScore")),
        repurchase_rate=to_float(get_value(raw, "RepurchaseRate", "repurchase_rate", "repurchaseRate")),
        sku_count=positive_int(get_value(raw, "SkuCount", "sku_count", "skuCount")),
        stock_count=positive_int(get_value(raw, "StockCount", "stock_count", "stockCount")),
        min_order_quantity=min_order if min_order is not None and min_order > 0 else None,
        drop_shipping=to_bool(get_value(raw, "IsDropShipping", "is_drop_shipping", "isDropShipping")),
        seller_identities=_string_list(get_value(raw, "SellerIdentities", "seller_identities", "sellerIdentities")),
        offer_identities=_string_list(get_value(raw, "OfferIdentities", "offer_identities", "offerIdentities")),
        wholesale_tiers=tiers,
        shipping_origin=str(get_value(raw, "ShippingOrigin", "shipping_origin", "shippingOrigin", default="") or "").strip(),
        shipping_time=str(get_value(raw, "ShippingTime", "shipping_time", "shippingTime", default="") or "").strip(),
        review_count=to_int(get_value(raw, "ReviewCount", "review_count", "reviewCount")),
        score=to_float(get_value(raw, "Score", "score")),
        service_detail=_service_detail(get_value(raw, "ServiceScoreDetail", "service_score_detail", "serviceScoreDetail")),
        matched_keywords=list(matched_keywords or []),
    )

def normalize_market_product(raw: Dict[str, Any], domain: int = 1, price_in_minor_units: bool = True) -> MarketProduct:
    asin = str(get_value(raw, "Asin", "ASIN", "asin", default="") or "").strip().upper()

    def money(name: str) -> Optional[float]:
        value = to_float(get_value(raw, name, name.lower()))
        if value is None or value < 0:
            return None
        return round(value / 100.0, 2) if price_in_minor_units else round(value, 2)

    price = money("Price")
    sale_price = money("SalesPrice")
    fba_fee = money("FbaFee")
    weight_value = to_float(get_value(raw, "Weight", "weight"))
    weight_kg = None
    if weight_value is not None and weight_value > 0:
        weight_kg = round(weight_value / 1000.0 if weight_value > 50 else weight_value, 3)
    package_size = get_value(raw, "Size", "package_size", "packageSize")
    package_size_cm = None
    if isinstance(package_size, list) and package_size:
        parts = re.findall(r"-?\d+(?:\.\d+)?", str(package_size[0]))
        if len(parts) >= 3:
            values = [float(part) for part in parts[:3]]
            if all(value > 0 for value in values):
                package_size_cm = values
    return MarketProduct(
        asin=asin,
        title=str(get_value(raw, "Title", "title", default="") or "").strip(),
        url=safe_product_url(get_value(raw, "Url", "url", "URL"), "amazon", asin, domain),
        image_url=safe_image_url(get_value(raw, "Photo", "photo", "main_image", "ImageUrl", "image_url")),
        brand=str(get_value(raw, "Brand", "brand", default="") or "").strip(),
        price_usd=price,
        sale_price_usd=sale_price or price,
        fba_fee_usd=fba_fee,
        monthly_sales=to_int(get_value(raw, "ListingSalesVolumeOfMonth", "listing_sales_volume_of_month", "monthly_sale_volume", "monthly_sales")),
        rating=to_float(get_value(raw, "Ratings", "star_rating", "rating", "Star")),
        reviews_count=to_int(get_value(raw, "RatingsCount", "ReviewsCount", "reviews_count", "review_count")),
        category=_market_category(raw),
        bsr_rank=to_int(get_value(raw, "Rank", "SalesRank", "bsr_rank")),
        weight_kg=weight_kg,
        package_size_cm=package_size_cm,
    )

def _market_category(raw: Dict[str, Any]) -> str:
    category = get_value(raw, "Category", "top_category", "category")
    if isinstance(category, list) and category:
        return str(category[0])
    if category:
        return str(category)
    bsr = get_value(raw, "BsrCategory", "bsr_category")
    if isinstance(bsr, list) and bsr and isinstance(bsr[0], list) and bsr[0]:
        return str(bsr[0][0])
    return ""

def read_keyword_specs(path: Path) -> List[KeywordSpec]:
    path = Path(path)
    if path.suffix.lower() == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            specs = []
            for row in reader:
                normalized = {_normalized_key(key): value for key, value in row.items()}
                supply = str(normalized.get("supplykeyword", "") or "").strip()
                if not supply:
                    continue
                specs.append(KeywordSpec(
                    supply_keyword=supply,
                    market_keyword=str(normalized.get("marketkeyword", supply) or supply).strip(),
                    category=str(normalized.get("category", "待确认") or "待确认").strip(),
                    priority=int(float(normalized.get("priority", 2) or 2)),
                    enabled=to_bool(normalized.get("enabled", "true")),
                    supply_match_terms=split_terms(normalized.get("supplymatchterms", "")),
                    supply_exclude_terms=split_terms(normalized.get("supplyexcludeterms", "")),
                    market_match_terms=split_terms(normalized.get("marketmatchterms", "")),
                    market_exclude_terms=split_terms(normalized.get("marketexcludeterms", "")),
                    supply_search_keyword=str(normalized.get("supplysearchkeyword", "") or "").strip(),
                ))
            return specs

    specs = []
    for line in path.read_text(encoding="utf-8").splitlines():
        keyword = line.strip()
        if keyword and not keyword.startswith("#"):
            specs.append(KeywordSpec(keyword, keyword, "待确认", 2, True))
    return specs
