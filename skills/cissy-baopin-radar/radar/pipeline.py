from typing import Any, Dict, List, Optional

from .client import SorftimeClient
from .branding import SORFTIME_SERVICE_URL, SORFTIME_TAG, supply_chain_notice
from .decision import decide_opportunity
from .evidence import EvidenceLedger
from .models import KeywordSpec, MarketSummary, RunStats, SupplyProduct
from .normalize import is_relevant, normalize_market_product, normalize_supply_product
from .patent_gate import build_patent_profile
from .scoring import calculate_profit_scenarios, compute_market_summary, score_opportunity, score_supply_candidate
from .supplier_gate import extract_common_feature_terms, extract_common_material_terms, extract_pack_count, qualify_supplier, score_supplier

def _record_api_result(stats: RunStats, endpoint_kind: str, status: str) -> None:
    if status in {"ok", "partial"}:
        setattr(stats, endpoint_kind + "_ok", getattr(stats, endpoint_kind + "_ok") + 1)
        if status == "partial":
            setattr(stats, endpoint_kind + "_partial", getattr(stats, endpoint_kind + "_partial") + 1)
            stats.request_warnings_total += 1
    elif status == "empty":
        setattr(stats, endpoint_kind + "_empty", getattr(stats, endpoint_kind + "_empty") + 1)
    elif status == "quota":
        setattr(stats, endpoint_kind + "_errors", getattr(stats, endpoint_kind + "_errors") + 1)
        stats.quota_errors_total += 1
        stats.request_errors_total += 1
    else:
        setattr(stats, endpoint_kind + "_errors", getattr(stats, endpoint_kind + "_errors") + 1)
        stats.request_errors_total += 1

def _merge_supply(base: SupplyProduct, update: SupplyProduct) -> SupplyProduct:
    data = base.to_dict()
    for key, value in update.to_dict().items():
        if key == "matched_keywords":
            continue
        if value not in (None, "", [], False) or data.get(key) in (None, "", [], False):
            data[key] = value
    data["matched_keywords"] = list(dict.fromkeys(base.matched_keywords + update.matched_keywords))
    return SupplyProduct(**data)

class RadarPipeline:
    def __init__(
        self,
        client: Any,
        stats: Optional[RunStats] = None,
        source: str = "cli",
        ledger: Optional[EvidenceLedger] = None,
        spec_profiles: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> None:
        self.client = client
        self.stats = stats or RunStats()
        self.source = source
        self.ledger = ledger
        self.spec_profiles = spec_profiles or {}

    def run(
        self,
        specs: List[KeywordSpec],
        detail_top: int = 3,
        max_moq: int = 100,
        min_stock: int = 100,
        min_service_score: float = 4.0,
        exchange_rate: float = 7.2,
        referral_rate: float = 0.15,
        first_leg_cost_usd: float = 1.2,
        first_leg_rate_usd_per_kg: float = 1.0,
        ad_rate: float = 0.15,
        return_rate: float = 0.05,
        storage_rate: float = 0.02,
        tariff_rate: float = 0.10,
        fx_buffer_rate: float = 0.03,
        market_domain: int = 1,
        supply_domain: int = 601,
        patent_top: int = 0,
        patent_country: str = "US",
    ) -> Dict[str, Any]:
        self.stats.keywords_total = len(specs)
        errors: List[Dict[str, Any]] = []
        warnings: List[Dict[str, Any]] = []
        market_by_keyword: Dict[str, MarketSummary] = {}
        market_products_by_keyword: Dict[str, List[Any]] = {}
        candidates_by_keyword: Dict[str, List[SupplyProduct]] = {}
        supply_by_id: Dict[str, SupplyProduct] = {}
        enriched_ids = set()
        market_evidence: Dict[str, str] = {}
        supply_evidence: Dict[str, str] = {}

        for spec in specs:
            market_result = self.client.request(
                "ProductSearchFromName",
                {"Name": spec.market_keyword, "PageIndex": 1},
                market_domain,
            )
            market_record_id = self._record_evidence(
                result=market_result,
                stage="G2",
                params={"name": spec.market_keyword, "site": "US", "page_index": 1},
            )
            if market_record_id:
                market_evidence[spec.supply_keyword] = market_record_id
            market_status = "empty" if market_result.status == "ok" and not market_result.items else market_result.status
            _record_api_result(self.stats, "market", market_status)
            if market_result.status in {"error", "quota"}:
                errors.append(self._error(spec, "amazon_search", market_result))
            elif market_result.status == "partial":
                warnings.append(self._error(spec, "amazon_search_partial", market_result))
            all_market_products = [
                normalize_market_product(item, market_domain, price_in_minor_units=(self.source != "mcp"))
                for item in market_result.items
            ]
            market_include = spec.market_match_terms or [spec.market_keyword]
            market_products = [
                product for product in all_market_products
                if is_relevant(product.title, market_include, spec.market_exclude_terms)
            ]
            self.stats.market_relevance_dropped += len(all_market_products) - len(market_products)
            if all_market_products and not market_products:
                self.stats.market_relevance_empty += 1
            summary = compute_market_summary(market_products)
            if summary is not None:
                market_by_keyword[spec.supply_keyword] = summary
            market_products_by_keyword[spec.supply_keyword] = market_products

            supply_result = self.client.request(
                "ProductSearchFromName",
                {"Name": spec.supply_search_keyword or spec.supply_keyword, "Page": 1},
                supply_domain,
            )
            supply_record_id = self._record_evidence(
                result=supply_result,
                stage="G3",
                params={"name": spec.supply_search_keyword or spec.supply_keyword, "page": 1},
            )
            if supply_record_id:
                supply_evidence[spec.supply_keyword] = supply_record_id
            supply_status = "empty" if supply_result.status == "ok" and not supply_result.items else supply_result.status
            _record_api_result(self.stats, "supply", supply_status)
            if supply_result.status in {"error", "quota"}:
                errors.append(self._error(spec, "1688_search", supply_result))
            elif supply_result.status == "partial":
                warnings.append(self._error(spec, "1688_search_partial", supply_result))

            self.stats.supply_candidates_raw += len(supply_result.items)
            for raw in supply_result.items:
                candidate = normalize_supply_product(raw, [spec.supply_keyword])
                supply_include = spec.supply_match_terms or [spec.supply_keyword]
                if not is_relevant(candidate.title, supply_include, spec.supply_exclude_terms):
                    self.stats.supply_candidates_dropped_irrelevant += 1
                    continue
                if not candidate.product_id:
                    self.stats.supply_candidates_dropped_missing_id += 1
                    continue
                if candidate.price_cny is None or candidate.price_cny <= 0:
                    self.stats.supply_candidates_dropped_invalid_price += 1
                    continue
                if supply_record_id:
                    candidate.evidence_refs.append(supply_record_id)
                if candidate.product_id in supply_by_id:
                    existing = supply_by_id[candidate.product_id]
                    existing.matched_keywords = list(dict.fromkeys(existing.matched_keywords + candidate.matched_keywords))
                    existing.evidence_refs = list(dict.fromkeys(existing.evidence_refs + candidate.evidence_refs))
                    self.stats.duplicates_removed += 1
                    continue
                supply_by_id[candidate.product_id] = candidate
            if supply_result.items and not any(
                spec.supply_keyword in candidate.matched_keywords for candidate in supply_by_id.values()
            ):
                self.stats.supply_relevance_empty += 1

        stage = list(supply_by_id.values())
        stage = [
            candidate for candidate in stage
            if candidate.min_order_quantity is None or candidate.min_order_quantity <= max_moq
        ]
        self.stats.supply_candidates_after_moq_filter = len(stage)
        stage = [
            candidate for candidate in stage
            if candidate.stock_count is None or candidate.stock_count >= min_stock
        ]
        self.stats.supply_candidates_after_stock_filter = len(stage)
        filtered = [
            candidate for candidate in stage
            if candidate.service_score is None or candidate.service_score >= min_service_score
        ]
        self.stats.supply_candidates_after_service_filter = len(filtered)

        for spec in specs:
            candidates = [
                candidate for candidate in filtered
                if spec.supply_keyword in candidate.matched_keywords
            ]
            candidates.sort(key=lambda item: (score_supply_candidate(item), item.sales_30d or 0), reverse=True)
            if detail_top > 0:
                for candidate in candidates[:detail_top]:
                    if candidate.product_id in enriched_ids:
                        continue
                    enriched_ids.add(candidate.product_id)
                    self._enrich_candidate(candidate, errors, supply_domain)
                candidates.sort(key=lambda item: (score_supply_candidate(item), item.sales_30d or 0), reverse=True)
            candidates_by_keyword[spec.supply_keyword] = candidates

        opportunities = []
        opportunity_risk: Dict[str, Dict[str, Any]] = {}
        for spec in specs:
            summary = market_by_keyword.get(spec.supply_keyword)
            candidates = candidates_by_keyword.get(spec.supply_keyword, [])
            profile = self.spec_profiles.get(spec.supply_keyword, {})
            if not profile and summary and summary.median_weight_kg:
                required = {
                    "weight_kg": {
                        "value": summary.median_weight_kg,
                        "tolerance": max(0.1, round(summary.median_weight_kg * 0.2, 3)),
                    },
                    "moq_max": max_moq,
                    "service_score_min": min_service_score,
                }
                market_titles = [product.title for product in market_products_by_keyword.get(spec.supply_keyword, [])]
                materials = extract_common_material_terms(market_titles)
                features = extract_common_feature_terms(market_titles)
                pack_counts = {extract_pack_count(title) for title in market_titles}
                pack_counts.discard(None)
                if materials:
                    required["material_any_of"] = materials
                if features:
                    required["function_any_of"] = features
                if len(pack_counts) == 1:
                    required["pack_count"] = next(iter(pack_counts))
                profile = {
                    "_source": "auto_market_spec",
                    "required": required,
                    "candidate_evidence": {},
                    "risk": {"patent_status": "not_run", "compliance_docs": False},
                }
            risk_profile = profile.get("risk", {}) if isinstance(profile, dict) else {}
            profit = None
            profit_candidate = None
            for candidate in candidates:
                candidate.supplier_score = score_supplier(
                    candidate,
                    market_price_usd=(summary.median_sale_price_usd or summary.median_price_usd) if summary else None,
                    exchange_rate=exchange_rate,
                )
                candidate.qualification = qualify_supplier(profile, candidate)
            candidates.sort(
                key=lambda item: (
                    1 if item.qualification.get("qualified_for_profit_calc") else 0,
                    item.supplier_score.get("score", 0),
                    item.sales_30d or 0,
                ),
                reverse=True,
            )
            qualified_candidates = [item for item in candidates if item.qualification.get("qualified_for_profit_calc")]
            profit_pool = qualified_candidates or candidates
            if summary and profit_pool:
                profit_candidate = profit_pool[0]
                best = profit_candidate
                sale_price = summary.median_sale_price_usd or summary.median_price_usd
                weight_kg = best.variation_weight_kg
                effective_first_leg = first_leg_cost_usd
                first_leg_basis = "configured_flat"
                if weight_kg is not None and weight_kg > 0:
                    effective_first_leg = max(first_leg_cost_usd, round(weight_kg * first_leg_rate_usd_per_kg, 2))
                    first_leg_basis = "estimated_from_sku_weight"
                profit = calculate_profit_scenarios(
                    market_price_usd=sale_price,
                    supply_price_cny=best.price_cny,
                    exchange_rate=exchange_rate,
                    first_leg_cost_usd=effective_first_leg,
                    fba_fee_usd=summary.median_fba_fee_usd,
                    referral_rate=referral_rate,
                    ad_rate=ad_rate,
                    return_rate=return_rate,
                    storage_rate=storage_rate,
                    tariff_rate=tariff_rate,
                    fx_buffer_rate=fx_buffer_rate,
                )
                if profit is not None:
                    profit["first_leg_basis"] = first_leg_basis
                    profit["profit_basis_product_id"] = best.product_id
                    profit["profit_basis_supplier_score"] = best.supplier_score.get("score")
                    profit["profit_basis_qualified"] = bool(best.qualification.get("qualified_for_profit_calc"))
                    if best.qualification.get("qualified_for_profit_calc"):
                        profit["cost_basis_status"] = "QUALIFIED_SPEC_PROVISIONAL_QUOTE"
                    else:
                        profit["cost_basis_status"] = "LEAD_ONLY_REFERENCE"
                    profit["decision_grade"] = False
            completeness = self._completeness(summary, candidates[0] if candidates else None, len(candidates))
            opportunity = score_opportunity(
                keyword=spec.supply_keyword,
                market_keyword=spec.market_keyword,
                category=spec.category,
                market_summary=summary,
                supply_candidates=candidates,
                profit=profit,
                completeness=completeness,
            )
            derived_from = []
            opportunity_evidence_refs = []
            if spec.supply_keyword in market_evidence:
                derived_from.append(market_evidence[spec.supply_keyword])
                opportunity_evidence_refs.append(market_evidence[spec.supply_keyword])
            if spec.supply_keyword in supply_evidence:
                opportunity_evidence_refs.append(supply_evidence[spec.supply_keyword])
            if profit_candidate is not None:
                derived_from.extend(profit_candidate.evidence_refs)
                opportunity_evidence_refs.extend(profit_candidate.evidence_refs)
            if self.ledger is not None and profit is not None:
                record = self.ledger.record(
                    tool="profit_scenario",
                    stage="G4",
                    params={"keyword": spec.supply_keyword},
                    payload=profit,
                    evidence_type="derived",
                    derived_from=list(dict.fromkeys(derived_from)),
                    formula="median_amazon_sale_price - supply_price_cny/exchange_rate - first_leg_cost_usd - referral_fee - fba_fee",
                )
                opportunity_evidence_refs.append(record["record_id"])
            opportunity["evidence_refs"] = list(dict.fromkeys(opportunity_evidence_refs))
            opportunity["risk_profile"] = risk_profile
            opportunity_risk[spec.supply_keyword] = risk_profile
            opportunities.append(opportunity)

        if patent_top > 0:
            ranked_for_patent = sorted(
                opportunities,
                key=lambda item: item["score"] if item["score"] is not None else -1,
                reverse=True,
            )
            for opportunity in ranked_for_patent[:patent_top]:
                keyword = opportunity.get("market_keyword") or opportunity.get("keyword") or ""
                patent_result = self.client.request("PatentSearchFromKeyword", {"Keyword": keyword}, market_domain)
                patent_record_id = self._record_evidence(
                    result=patent_result,
                    stage="G6",
                    params={"keyword": keyword, "country": patent_country, "operation": "patent_keyword"},
                )
                patent_profile = build_patent_profile(patent_result.items, patent_country, patent_result.tool_name or "patent_search_from_keyword")
                if patent_record_id:
                    patent_profile["evidence_ref"] = patent_record_id
                    opportunity.setdefault("evidence_refs", []).append(patent_record_id)
                opportunity["patent_profile"] = patent_profile
                current_risk = dict(opportunity_risk.get(opportunity.get("keyword"), {}))
                if current_risk.get("patent_status") not in {"high_risk", "cleared"}:
                    current_risk["patent_status"] = patent_profile["status"]
                opportunity_risk[opportunity.get("keyword")] = current_risk

        required_stages = {"G2", "G3", "G4"}
        if self.ledger is not None:
            evidence_gate = self.ledger.verify(required_stages=required_stages, fresh_hours=168)
        else:
            evidence_gate = {"passed": False, "errors": ["未配置证据台账"], "record_count": 0, "stages": []}

        for opportunity in opportunities:
            if self.ledger is not None:
                opportunity_evidence_gate = self.ledger.verify_subset(
                    opportunity.get("evidence_refs", []),
                    required_stages=required_stages,
                    fresh_hours=168,
                )
            else:
                opportunity_evidence_gate = {"passed": False, "errors": ["未配置证据台账"], "record_count": 0, "stages": []}
            opportunity["evidence_gate"] = opportunity_evidence_gate
            qualified_count = sum(
                1 for candidate in opportunity.get("supply_candidates", [])
                if (candidate.get("qualification") or {}).get("qualified_for_profit_calc")
            )
            opportunity["decision"] = decide_opportunity(
                score=opportunity.get("score"),
                profit=opportunity.get("profit"),
                qualified_supplier_count=qualified_count,
                evidence_gate=opportunity_evidence_gate,
                risk_profile=opportunity_risk.get(opportunity.get("keyword"), {}),
            )

        opportunities.sort(key=lambda item: item["score"] if item["score"] is not None else -1, reverse=True)
        evidence_gate["per_keyword_passed"] = all(item.get("evidence_gate", {}).get("passed") for item in opportunities)
        ranked = sorted(filtered, key=lambda item: (score_supply_candidate(item), item.sales_30d or 0), reverse=True)
        supply_candidates = []
        for candidate in ranked:
            item = candidate.to_dict()
            item["supply_score"] = score_supply_candidate(candidate)
            supply_candidates.append(item)

        status = self._run_status()
        provenance = self.client.provenance() if hasattr(self.client, "provenance") else {}
        currency_note = (
            "Amazon 价格 USD（MCP 原始美元）；1688 价格 CNY；不混算销量。"
            if self.source == "mcp"
            else "Amazon 价格 USD（Sorftime 分转美元）；1688 价格 CNY；不混算销量。"
        )
        return {
            "meta": {
                "skill": "跨境爆品雷达",
                "version": "4.3.0",
                "data_source": "Sorftime MCP" if self.source == "mcp" else "Sorftime CLI",
                "sorftime_tag": SORFTIME_TAG,
                "sorftime_service_url": SORFTIME_SERVICE_URL,
                "tag_notice": supply_chain_notice(),
                "market_domain": market_domain,
                "supply_domain": supply_domain,
                "currency_note": currency_note,
            },
            "assumptions": {
                "exchange_rate": exchange_rate,
                "referral_rate": referral_rate,
                "first_leg_cost_usd": first_leg_cost_usd,
                "first_leg_rate_usd_per_kg": first_leg_rate_usd_per_kg,
                "ad_rate": ad_rate,
                "return_rate": return_rate,
                "storage_rate": storage_rate,
                "tariff_rate": tariff_rate,
                "fx_buffer_rate": fx_buffer_rate,
                "max_moq": max_moq,
                "min_stock": min_stock,
                "min_service_score": min_service_score,
                "note": "汇率、头程、佣金和利润均为可配置估算参数，不是实时平台数据。",
            },
            "run": {
                "status": status,
                "stats": self.stats.to_dict(),
                "errors": errors,
                "warnings": warnings,
                "provenance": provenance,
                "evidence_gate": evidence_gate,
            },
            "opportunities": opportunities,
            "supply_candidates": supply_candidates,
        }

    def _enrich_candidate(self, candidate: SupplyProduct, errors: List[Dict[str, Any]], supply_domain: int) -> None:
        detail = self.client.request("ProductRequest", {"ProductId": candidate.product_id}, supply_domain)
        detail_record_id = self._record_evidence(
            result=detail, stage="G3", params={"product_id": candidate.product_id, "operation": "detail"}
        )
        if detail_record_id:
            candidate.evidence_refs.append(detail_record_id)
        detail_status = "empty" if detail.status == "ok" and not detail.items else detail.status
        _record_api_result(self.stats, "detail", detail_status)
        if detail.status in {"error", "quota"}:
            errors.append({
                "keyword": ",".join(candidate.matched_keywords),
                "stage": "1688_detail",
                "endpoint": detail.endpoint,
                "code": detail.code,
                "message": detail.message,
            })
        elif detail.status == "ok":
            detail_items = detail.items
            if len(detail_items) == 1:
                merged = _merge_supply(candidate, normalize_supply_product(detail_items[0], candidate.matched_keywords))
                candidate.__dict__.update(merged.__dict__)

        variations = self.client.request("ProductVariations", {"ProductId": candidate.product_id}, supply_domain)
        variation_record_id = self._record_evidence(
            result=variations, stage="G3", params={"product_id": candidate.product_id, "operation": "variations"}
        )
        if variation_record_id:
            candidate.evidence_refs.append(variation_record_id)
        variation_status = "empty" if variations.status == "ok" and not variations.items else variations.status
        _record_api_result(self.stats, "variation", variation_status)
        if variations.status in {"error", "quota"}:
            errors.append({
                "keyword": ",".join(candidate.matched_keywords),
                "stage": "1688_variations",
                "endpoint": variations.endpoint,
                "code": variations.code,
                "message": variations.message,
            })
        elif variations.status == "ok" and variations.items:
            from .normalize import get_value, to_float, to_int
            prices = [to_float(get_value(item, "Price", "price")) for item in variations.items]
            stocks = [to_int(get_value(item, "Stock", "stock")) for item in variations.items]
            weights = [to_float(get_value(item, "Weight", "weight")) for item in variations.items]
            prices = [value for value in prices if value is not None]
            stocks = [value for value in stocks if value is not None]
            weights = [value for value in weights if value is not None]
            candidate.variation_count = len(variations.items)
            candidate.variation_stock = sum(stocks)
            candidate.variation_price_min_cny = min(prices) if prices else None
            candidate.variation_price_max_cny = max(prices) if prices else None
            candidate.variation_weight_kg = max(weights) if weights else None
            dims = []
            for item in variations.items:
                values = [
                    to_float(get_value(item, "Length", "length")),
                    to_float(get_value(item, "Width", "width")),
                    to_float(get_value(item, "Height", "height")),
                ]
                if all(value is not None and value > 0 for value in values):
                    dims.append(sorted(values, reverse=True))
            if dims:
                candidate.variation_dimensions_cm = [
                    round(sum(values) / len(values), 2) for values in zip(*dims)
                ]
            if candidate.stock_count is None and stocks:
                candidate.stock_count = sum(stocks)

    def _record_evidence(self, result: Any, stage: str, params: Dict[str, Any]) -> Optional[str]:
        if self.ledger is None:
            return None
        evidence_type = "observed" if result.status in {"ok", "partial"} else "missing"
        payload = result.data if result.data is not None else {"status": result.status, "message": result.message}
        record = self.ledger.record(
            tool=result.tool_name or result.endpoint,
            stage=stage,
            params=params,
            payload=payload,
            evidence_type=evidence_type,
            source_label="Sorftime MCP" if result.source == "mcp" else "Sorftime CLI",
            channel=result.source,
        )
        return record["record_id"]

    def _completeness(self, summary: Optional[MarketSummary], candidate: Optional[SupplyProduct], supply_count: int = 0) -> float:
        checks = [
            summary is not None,
            summary is not None and summary.total_monthly_sales > 0,
            summary is not None and summary.median_sale_price_usd is not None,
            summary is not None and summary.median_fba_fee_usd is not None,
            summary is not None and summary.product_count >= 5,
            summary is not None and summary.product_count >= 20,
            candidate is not None,
            candidate is not None and candidate.price_cny is not None,
            candidate is not None and candidate.min_order_quantity is not None,
            candidate is not None and candidate.stock_count is not None,
            candidate is not None and candidate.service_score is not None,
            candidate is not None and candidate.variation_weight_kg is not None,
            supply_count >= 2,
        ]
        return sum(1 for item in checks if item) / len(checks)

    def _run_status(self) -> str:
        successes = self.stats.market_ok + self.stats.supply_ok
        errors = self.stats.request_errors_total
        if errors and successes == 0:
            return "failed"
        if successes == 0:
            return "no_data"
        if errors or self.stats.request_warnings_total or self.stats.market_relevance_empty or self.stats.supply_relevance_empty:
            return "partial"
        if self.stats.market_ok == 0 or self.stats.supply_ok == 0:
            return "partial"
        return "ok"

    @staticmethod
    def _error(spec: KeywordSpec, stage: str, result: Any) -> Dict[str, Any]:
        return {
            "keyword": spec.supply_keyword,
            "stage": stage,
            "endpoint": result.endpoint,
            "code": result.code,
            "message": result.message,
            "status": result.status,
        }
