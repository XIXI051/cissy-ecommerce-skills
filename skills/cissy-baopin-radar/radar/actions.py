from typing import Any, Dict, List

def build_supplier_action_plan(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    plan = []
    for opportunity in data.get("opportunities", []):
        decision = opportunity.get("decision") or {}
        if decision.get("status") in {"NO_GO", "BLOCKED_EVIDENCE"}:
            continue
        for candidate in (opportunity.get("supply_candidates") or [])[:3]:
            qualification = candidate.get("qualification") or {}
            qualification_status = qualification.get("status") or "UNKNOWN"
            if qualification_status == "NOT_QUALIFIED":
                continue
            missing = decision.get("missing_evidence") or []
            qualified = qualification_status == "QUALIFIED_FOR_PROFIT"
            text = (
                "您好，我们正在评估【{keyword}】的跨境供货方案。请提供："
                "1）含税阶梯价及对应MOQ；2）包装尺寸、重量和装箱数；"
                "3）打样费、样品周期和大货交期；4）发货仓/发货地及可发港口；"
                "5）一件代发费用和售后规则；6）材质、检测报告及目标站点合规文件。"
                "商品：{title}；链接：{url}。请逐项书面回复，便于进入样品与审厂评估。"
            ).format(
                keyword=opportunity.get("keyword", ""),
                title=candidate.get("title", ""),
                url=candidate.get("url", ""),
            )
            spec_text = (
                "请先补充规格并书面确认【{keyword}】候选信息：缺失项 {missing}；"
                "同时提供含税阶梯价、MOQ、包装尺寸/重量/装箱数、材质和目标站点合规文件。"
                "商品：{title}；链接：{url}。"
            ).format(
                keyword=opportunity.get("keyword", ""),
                missing="、".join(qualification.get("missing") or []) or "目标规格证据",
                title=candidate.get("title", ""),
                url=candidate.get("url", ""),
            )
            plan.append({
                "keyword": opportunity.get("keyword"),
                "opportunity_score": opportunity.get("score"),
                "decision_status": decision.get("status"),
                "product_id": candidate.get("product_id"),
                "title": candidate.get("title"),
                "store_name": candidate.get("store_name"),
                "product_url": candidate.get("url"),
                "current_price_cny": candidate.get("price_cny"),
                "current_moq": candidate.get("min_order_quantity"),
                "observed_weight_kg": candidate.get("variation_weight_kg"),
                "observed_dimensions_cm": candidate.get("variation_dimensions_cm"),
                "supplier_score": (candidate.get("supplier_score") or {}).get("score"),
                "qualification_status": qualification_status,
                "qualification_missing": qualification.get("missing") or [],
                "action_type": "request_quote_and_sample" if qualified else "request_spec_and_quote",
                "sample_eligible": qualified,
                "missing_evidence": missing,
                "sample_request_text": text if qualified else None,
                "spec_request_text": spec_text,
                "quote_request_fields": [
                    "含税阶梯价与对应MOQ",
                    "包装尺寸/重量/装箱数",
                    "打样费与样品周期",
                    "大货交期与产能",
                    "发货地/装运港",
                    "一件代发费用",
                    "退换货与售后责任",
                ],
                "qc_checklist": [
                    "尺寸、重量、材质与样品一致",
                    "批量色差、气味、外观和做工",
                    "包装跌落、挤压和运输适配",
                    "SKU规格与Amazon变体映射",
                    "批次稳定性与抽检标准",
                ],
                "logistics_requirements": [
                    "单件毛重/净重与箱规",
                    "CBM与装柜量",
                    "头程报价、时效和目的地",
                    "旺季附加费与超尺寸费",
                ],
                "compliance_requirements": [
                    "目标站点禁限售核对",
                    "材料/标签/认证文件",
                    "专利与版权初筛",
                    "进口商/责任主体要求",
                ],
                "manual_send_required": True,
                "auto_send": False,
            })
    return plan
