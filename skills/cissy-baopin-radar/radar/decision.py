from typing import Any, Dict, List, Optional

def decide_opportunity(
    score: Optional[float],
    profit: Optional[Dict[str, Any]],
    qualified_supplier_count: int,
    evidence_gate: Dict[str, Any],
    risk_profile: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    risk = risk_profile or {}
    missing: List[str] = []
    reasons: List[str] = []
    patent_status = str(risk.get("patent_status") or "not_run")
    compliance_docs = risk.get("compliance_docs") is True
    margin = (profit or {}).get("decision_margin_pct", (profit or {}).get("estimated_net_margin_pct")) if profit else None

    if not evidence_gate.get("passed"):
        return {
            "status": "BLOCKED_EVIDENCE",
            "actionable_for_sampling": False,
            "reasons": ["证据台账未通过，禁止基于当前数据做采购判断。"],
            "missing_evidence": ["evidence_gate"],
            "patent_status": patent_status,
            "compliance_docs": compliance_docs,
        }

    if margin is not None and margin < 0:
        return {
            "status": "NO_GO",
            "actionable_for_sampling": False,
            "reasons": ["参考利润情景为负。"],
            "missing_evidence": [],
            "patent_status": patent_status,
            "compliance_docs": compliance_docs,
        }

    if patent_status == "high_risk":
        return {
            "status": "NO_GO",
            "actionable_for_sampling": False,
            "reasons": ["专利筛查存在高风险证据，未解除前不得采购或放量。"],
            "missing_evidence": ["patent_clearance"],
            "patent_status": patent_status,
            "compliance_docs": compliance_docs,
        }

    if score is None:
        missing.append("opportunity_score")
    if qualified_supplier_count <= 0:
        missing.append("qualified_supplier")
    if patent_status == "keyword_hits_need_review":
        missing.append("patent_review")
    elif patent_status == "keyword_no_hits":
        missing.append("patent_image_search")
    elif patent_status not in {"low_risk", "cleared"}:
        missing.append("patent_screen")
    if not compliance_docs:
        missing.append("compliance_docs")
    if margin is None:
        missing.append("profit_scenario")
    elif margin < 20:
        reasons.append("参考净利率低于 20%，利润空间不足以支持正式立项。")

    if qualified_supplier_count <= 0:
        reasons.append("没有通过目标规格合格门的供应商，当前只能作为线索。")
        status = "WATCHLIST"
        actionable = False
    elif missing or (score is not None and score < 75) or (margin is not None and margin < 20):
        reasons.append("已有合格供应商，但专利、合规、利润或评分闸门尚未全部满足。")
        status = "CAUTION"
        actionable = True
    else:
        reasons.append("证据、规格、利润、专利与合规闸门全部通过，可进入样品验证。")
        status = "GO_CANDIDATE"
        actionable = True

    return {
        "status": status,
        "actionable_for_sampling": actionable,
        "reasons": reasons,
        "missing_evidence": sorted(set(missing)),
        "patent_status": patent_status,
        "compliance_docs": compliance_docs,
    }

def build_watchlist(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    action_map = {
        "target_spec_profile": "补充目标规格：尺寸、重量、材质、包装和适用场景。",
        "qualified_supplier": "补齐候选规格证据并执行供应商合格门。",
        "patent_screen": "执行关键词/图片专利初筛，并由人工复核高相关专利。",
        "patent_review": "打开重点专利详情/PDF，人工比对产品外观与权利要求。",
        "patent_image_search": "关键词未发现命中，但仍需执行图片专利检索并人工复核。",
        "compliance_docs": "核对目标站点认证、标签、材料与禁限售要求。",
        "supplier_quote": "索取含税、包装、运费和阶梯价的正式报价。",
        "profit_scenario": "补齐售价、FBA、佣金、头程和真实采购成本。",
        "evidence_gate": "修复或补采证据台账后重新运行。",
    }
    result = []
    for opportunity in data.get("opportunities", []):
        decision = opportunity.get("decision") or {}
        if decision.get("status") not in {"WATCHLIST", "CAUTION"}:
            continue
        missing = list(decision.get("missing_evidence") or [])
        actions = [action_map.get(item, "人工复核：%s" % item) for item in missing]
        if not actions:
            actions = ["人工复核供应链、专利、合规和利润假设。"]
        result.append({
            "keyword": opportunity.get("keyword"),
            "score": opportunity.get("score"),
            "status": decision.get("status"),
            "reasons": decision.get("reasons", []),
            "missing_evidence": missing,
            "next_actions": actions,
            "watch_triggers": [
                "1688 报价或 MOQ 变化超过 10%",
                "供应商库存跌破安全库存",
                "Amazon 中位售价或销量连续 2 周恶化",
                "出现高相关专利、合规或侵权风险",
            ],
        })
    result.sort(key=lambda item: item.get("score") or -1, reverse=True)
    return result
