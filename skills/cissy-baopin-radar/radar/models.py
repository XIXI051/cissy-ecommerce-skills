from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

@dataclass
class KeywordSpec:
    supply_keyword: str
    market_keyword: str
    category: str
    priority: int = 2
    enabled: bool = True
    supply_match_terms: List[str] = field(default_factory=list)
    supply_exclude_terms: List[str] = field(default_factory=list)
    market_match_terms: List[str] = field(default_factory=list)
    market_exclude_terms: List[str] = field(default_factory=list)
    supply_search_keyword: str = ""

@dataclass
class SupplyProduct:
    product_id: str
    title: str
    url: Optional[str]
    image_url: Optional[str]
    store_name: str
    price_cny: Optional[float]
    sales_30d: Optional[int]
    service_score: Optional[float]
    repurchase_rate: Optional[float]
    sku_count: Optional[int]
    stock_count: Optional[int]
    min_order_quantity: Optional[int]
    drop_shipping: bool
    seller_identities: List[str] = field(default_factory=list)
    offer_identities: List[str] = field(default_factory=list)
    wholesale_tiers: List[Dict[str, Any]] = field(default_factory=list)
    shipping_origin: str = ""
    shipping_time: str = ""
    review_count: Optional[int] = None
    score: Optional[float] = None
    service_detail: List[Dict[str, Any]] = field(default_factory=list)
    matched_keywords: List[str] = field(default_factory=list)
    variation_count: int = 0
    variation_stock: int = 0
    variation_price_min_cny: Optional[float] = None
    variation_price_max_cny: Optional[float] = None
    variation_weight_kg: Optional[float] = None
    variation_dimensions_cm: Optional[List[float]] = None
    supplier_score: Dict[str, Any] = field(default_factory=dict)
    qualification: Dict[str, Any] = field(default_factory=dict)
    evidence_refs: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

@dataclass
class MarketProduct:
    asin: str
    title: str
    url: Optional[str]
    image_url: Optional[str]
    brand: str
    price_usd: Optional[float]
    sale_price_usd: Optional[float]
    fba_fee_usd: Optional[float]
    monthly_sales: Optional[int]
    rating: Optional[float]
    reviews_count: Optional[int]
    category: str
    bsr_rank: Optional[int]
    weight_kg: Optional[float] = None
    package_size_cm: Optional[List[float]] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

@dataclass
class MarketSummary:
    product_count: int
    total_monthly_sales: int
    median_price_usd: Optional[float]
    median_sale_price_usd: Optional[float]
    median_reviews: Optional[float]
    avg_rating: Optional[float]
    median_fba_fee_usd: Optional[float]
    top3_sales_share_pct: Optional[float]
    top10_sales_share_pct: Optional[float]
    sample_products: List[Dict[str, Any]] = field(default_factory=list)
    median_weight_kg: Optional[float] = None
    median_package_size_cm: Optional[List[float]] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

@dataclass
class RunStats:
    keywords_total: int = 0
    market_ok: int = 0
    market_partial: int = 0
    market_empty: int = 0
    market_errors: int = 0
    supply_ok: int = 0
    supply_partial: int = 0
    supply_empty: int = 0
    supply_errors: int = 0
    supply_candidates_raw: int = 0
    supply_candidates_dropped_missing_id: int = 0
    supply_candidates_dropped_invalid_price: int = 0
    supply_candidates_after_moq_filter: int = 0
    supply_candidates_after_stock_filter: int = 0
    supply_candidates_after_service_filter: int = 0
    duplicates_removed: int = 0
    detail_ok: int = 0
    detail_empty: int = 0
    detail_errors: int = 0
    variation_ok: int = 0
    variation_empty: int = 0
    variation_errors: int = 0
    request_errors_total: int = 0
    request_warnings_total: int = 0
    quota_errors_total: int = 0
    market_relevance_dropped: int = 0
    market_relevance_empty: int = 0
    supply_candidates_dropped_irrelevant: int = 0
    supply_relevance_empty: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
