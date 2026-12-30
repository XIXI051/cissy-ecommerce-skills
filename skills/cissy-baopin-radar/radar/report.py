import html
from pathlib import Path
from string import Template
from typing import Any, Dict, List, Optional

from .normalize import safe_image_url, safe_product_url
from .branding import SORFTIME_SERVICE_URL, SORFTIME_TAG, quota_notice

SERVICE_URL = SORFTIME_SERVICE_URL

def _e(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)

def _num(value: Any, suffix: str = "", digits: int = 0) -> str:
    if value is None or value == "":
        return "缺数据"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return _e(value)
    if digits <= 0:
        return f"{number:,.0f}{suffix}"
    return f"{number:,.{digits}f}{suffix}"

def _image_tag(url: Any, alt: str, css_class: str = "thumb") -> str:
    safe_url = safe_image_url(url)
    if safe_url:
        return '<img class="%s" src="%s" alt="%s" loading="lazy">' % (
            _e(css_class), _e(safe_url), _e(alt)
        )
    return '<div class="%s placeholder">暂无主图</div>' % _e(css_class)

def _product_link(url: Any, product_id: Any, source: str, label: str) -> str:
    safe_url = safe_product_url(url, source, str(product_id or ""), 1)
    if not safe_url:
        return '<span class="muted">%s（链接缺失）</span>' % _e(label)
    return '<a href="%s" target="_blank" rel="noopener noreferrer">%s</a>' % (_e(safe_url), _e(label))

def _bar(label: str, value: Any, maximum: float) -> str:
    number = float(value or 0)
    width = min(100.0, max(0.0, number / maximum * 100.0)) if maximum else 0.0
    return (
        '<div class="bar-row"><span>%s</span><div class="bar"><i style="width:%.1f%%"></i></div>'
        '<b>%s/%s</b></div>'
    ) % (_e(label), width, _num(number, digits=1), _num(maximum, digits=0))

def _score_bars(breakdown: Dict[str, Any]) -> str:
    definitions = [
        ("demand", "市场需求", 25),
        ("competition", "竞争可进入性", 20),
        ("supply_chain", "供应链质量", 20),
        ("profit", "利润空间", 20),
        ("differentiation", "上新及差异化", 10),
        ("completeness", "数据完整性", 5),
    ]
    return "".join(_bar(label, breakdown.get(key), maximum) for key, label, maximum in definitions)

def _market_block(summary: Optional[Dict[str, Any]]) -> str:
    if not summary:
        return '<div class="empty">Amazon 市场端无可用数据，不做机会评分。</div>'
    return """
    <div class="metric-grid">
      <div><span>Amazon 在售样本</span><b>{count}</b></div>
      <div><span>Amazon 近30天销量（估算）</span><b>{sales}</b></div>
      <div><span>Amazon 中位售价</span><b>{price}</b></div>
      <div><span>Amazon 中位评论数</span><b>{reviews}</b></div>
      <div><span>Amazon 平均星级</span><b>{rating}</b></div>
      <div><span>Top10 销量占比</span><b>{top10}</b></div>
    </div>
    """.format(
        count=_num(summary.get("product_count")),
        sales=_num(summary.get("total_monthly_sales")),
        price=_num(summary.get("median_sale_price_usd"), " USD", 2),
        reviews=_num(summary.get("median_reviews")),
        rating=_num(summary.get("avg_rating"), " / 5", 2),
        top10=_num(summary.get("top10_sales_share_pct"), "%", 1),
    )

def _profit_block(profit: Optional[Dict[str, Any]]) -> str:
    if not profit:
        return '<div class="empty">利润数据不足；不输出无依据的利润结论。</div>'
    margin = profit.get("estimated_net_margin_pct")
    margin_class = "good" if margin is not None and margin >= 15 else "warn" if margin is not None and margin >= 0 else "bad"
    scenarios = profit.get("scenarios") or {}
    scenario_html = ""
    if scenarios:
        scenario_html = '<div class="scenario-grid">' + "".join(
            '<div class="scenario scenario-{key}"><span>{label}情景</span><b>{profit} USD</b><small>{margin}%</small></div>'.format(
                key=_e(key),
                label=_e(value.get("label", key)),
                profit=_num(value.get("estimated_net_profit_usd"), digits=2),
                margin=_num(value.get("estimated_net_margin_pct"), digits=1),
            )
            for key, value in scenarios.items()
        ) + "</div>"
    return """
    <div class="profit {margin_class}">
      <div><span>估算净利/件</span><b>{profit} USD</b></div>
      <div><span>估算净利率</span><b>{margin}</b></div>
      <div><span>采购成本</span><b>{cost} USD</b></div>
      <div><span>FBA 费用</span><b>{fba} USD</b></div>
      <div><span>佣金估算</span><b>{referral} USD</b></div>
    </div>
    {scenario_html}
    <p class="fine">利润依据：供应商 {basis_id} · 合格状态 {qualified} · 供应商分 {basis_score}</p>
    <p class="fine">{note}</p>
    """.format(
        margin_class=margin_class,
        profit=_num(profit.get("estimated_net_profit_usd"), digits=2),
        margin=_num(margin, "%", 1),
        cost=_num(profit.get("product_cost_usd"), digits=2),
        fba=_num(profit.get("fba_fee_usd"), digits=2),
        referral=_num(profit.get("estimated_referral_fee_usd"), digits=2),
        scenario_html=scenario_html,
        basis_id=_e(profit.get("profit_basis_product_id", "未记录")),
        qualified="合格" if profit.get("profit_basis_qualified") else "参考/未合格",
        basis_score=_num(profit.get("profit_basis_supplier_score"), digits=1),
        note=_e(profit.get("note", "估算值，需按实际报价复核。")),
    )

def _supply_cards(candidates: List[Dict[str, Any]]) -> str:
    if not candidates:
        return '<div class="empty">没有通过结构化条件筛选的 1688 候选。</div>'
    cards = []
    for candidate in candidates[:5]:
        tags = candidate.get("seller_identities", []) + candidate.get("offer_identities", [])
        tag_html = "".join('<span class="tag">%s</span>' % _e(tag) for tag in tags[:5])
        drop = "支持一件代发" if candidate.get("drop_shipping") else "未标记代发"
        supplier = candidate.get("supplier_score") or {}
        qualification = candidate.get("qualification") or {}
        supplier_score = supplier.get("score")
        qualification_status = qualification.get("status") or "UNKNOWN"
        profile_source = qualification.get("profile_source") or "UNKNOWN"
        authenticity_code = (supplier.get("authenticity") or {}).get("status") or "UNKNOWN"
        authenticity = {
            "factory_tagged": "工厂标签（未核验）",
            "certified_supplier": "认证商家（未验厂）",
            "platform_lead": "平台线索",
            "unknown": "未知",
        }.get(authenticity_code, authenticity_code)
        cards.append("""
        <article class="product-card">
          {image}
          <div class="product-body">
            <div class="tags">{tags}</div>
            <h4>{title}</h4>
            <p class="store">{store}</p>
            <div class="product-metrics">
              <span>采购价 <b>¥{price}</b></span>
              <span>1688 近30天供应端销量 <b>{sales}</b></span>
              <span>起订量 <b>{moq}</b></span>
              <span>库存 <b>{stock}</b></span>
              <span>服务分 <b>{service}</b></span>
              <span>供应商分 <b>{supplier_score}</b></span>
              <span>规格状态 <b>{qualification}</b></span>
              <span>规格来源 <b>{profile_source}</b></span>
              <span>供应商类型 <b>{authenticity}</b></span>
              <span><b>{drop}</b></span>
            </div>
            {link}
          </div>
        </article>
        """.format(
            image=_image_tag(candidate.get("image_url"), candidate.get("title", ""), "product-img"),
            tags=tag_html,
            title=_e(candidate.get("title", "未命名商品")),
            store=_e(candidate.get("store_name", "店铺未知")),
            price=_num(candidate.get("price_cny"), digits=2),
            sales=_num(candidate.get("sales_30d")),
            moq=_num(candidate.get("min_order_quantity")),
            stock=_num(candidate.get("variation_stock") or candidate.get("stock_count")),
            service=_num(candidate.get("service_score"), digits=1),
            supplier_score=_num(supplier_score, digits=1),
            qualification=_e(qualification_status),
            profile_source=_e(profile_source),
            authenticity=_e(authenticity),
            drop=_e(drop),
            link=_product_link(candidate.get("url"), candidate.get("product_id"), "1688", "打开 1688 商品"),
        ))
    return "".join(cards)

def _decision_block(decision: Dict[str, Any]) -> str:
    status = str(decision.get("status") or "UNKNOWN")
    css = {
        "GO_CANDIDATE": "decision-go",
        "CAUTION": "decision-caution",
        "WATCHLIST": "decision-watch",
        "NO_GO": "decision-no",
        "BLOCKED_EVIDENCE": "decision-blocked",
    }.get(status, "decision-watch")
    reasons = "".join("<li>%s</li>" % _e(reason) for reason in decision.get("reasons", []))
    missing = " / ".join(_e(item) for item in decision.get("missing_evidence", [])) or "无"
    actionable = "可进入样品验证" if decision.get("actionable_for_sampling") else "不可进入采购/样品确认"
    return """
    <div class="decision-panel {css}">
      <div><span>决策状态</span><strong>{status}</strong></div>
      <div><span>下一步</span><b>{actionable}</b></div>
      <div class="decision-detail"><ul>{reasons}</ul><p>缺失证据：{missing}</p></div>
    </div>
    """.format(css=css, status=_e(status), actionable=_e(actionable), reasons=reasons or "<li>见缺失证据</li>", missing=missing)

def _opportunity_card(item: Dict[str, Any]) -> str:
    score = item.get("score")
    confidence = {"high": "高", "medium": "中", "low": "低"}.get(item.get("confidence"), "低")
    candidates = item.get("supply_candidates", [])
    hero = candidates[0] if candidates else {}
    score_text = "未评分" if score is None else _num(score, digits=1)
    decision_html = _decision_block(item.get("decision") or {})
    return """
    <section class="opportunity">
      <div class="opportunity-head">
        <div>
          <span class="eyebrow">{category}</span>
          <h2>{keyword}</h2>
          <p>Amazon 对应词：{market_keyword}</p>
        </div>
        <div class="score-box"><span>规则评分</span><strong>{score}</strong><small>/100 · 置信度 {confidence}</small></div>
      </div>
      {decision}
      <div class="split">
        <div>
          <h3>Amazon 市场端</h3>
          {market}
        </div>
        <div>
          <h3>1688 供应端</h3>
          <div class="supply-hero">
            {hero_image}
            <div><b>{hero_title}</b><p>采购价 ¥{hero_price} · 起订量 {hero_moq} · 服务分 {hero_service}</p></div>
          </div>
        </div>
      </div>
      <h3>评分拆解</h3>
      {bars}
      <h3>利润情景（估算）</h3>
      {profit}
      <h3>Top 候选商品</h3>
      <div class="product-grid">{products}</div>
    </section>
    """.format(
        category=_e(item.get("category", "待确认")),
        keyword=_e(item.get("keyword", "")),
        market_keyword=_e(item.get("market_keyword", "")),
        score=score_text,
        confidence=_e(confidence),
        decision=decision_html,
        market=_market_block(item.get("market_summary")),
        hero_image=_image_tag(hero.get("image_url"), hero.get("title", ""), "hero-img"),
        hero_title=_e(hero.get("title", "无通过筛选的候选")),
        hero_price=_num(hero.get("price_cny"), digits=2),
        hero_moq=_num(hero.get("min_order_quantity")),
        hero_service=_num(hero.get("service_score"), digits=1),
        bars=_score_bars(item.get("score_breakdown", {})),
        profit=_profit_block(item.get("profit")),
        products=_supply_cards(candidates),
    )

def _stats_cards(stats: Dict[str, Any], opportunities: List[Dict[str, Any]]) -> str:
    scored = [item for item in opportunities if item.get("score") is not None]
    top = scored[0]["score"] if scored else None
    values = [
        ("关键词", stats.get("keywords_total", 0), "本轮扫描"),
        ("1688 原始候选", stats.get("supply_candidates_raw", 0), "含重复与无效 ID"),
        ("通过筛选", stats.get("supply_candidates_after_service_filter", 0), "MOQ / 库存 / 服务分"),
        ("已评分机会", len(scored), "市场与供应双端齐全"),
        ("最高分", top, "100 分制规则评分"),
        ("接口错误", stats.get("request_errors_total", 0), "空结果不计为错误"),
    ]
    return "".join('<div class="stat"><span>%s</span><b>%s</b><small>%s</small></div>' % (
        _e(label), _num(value, digits=1 if label == "最高分" else 0), _e(note)
    ) for label, value, note in values)

def _summary(opportunities: List[Dict[str, Any]], run: Dict[str, Any]) -> str:
    if run.get("status") == "failed":
        return '<div class="alert bad"><b>本轮无有效数据。</b>接口失败或额度异常，不能把失败误判成“没有爆品”。请查看错误明细后重跑。</div>'
    scored = [item for item in opportunities if item.get("score") is not None]
    if not scored:
        return '<div class="alert warn"><b>本轮没有形成双端评分机会。</b>可能是市场或供应端为空，也可能是结构化筛选过严；请查看统计和错误明细。</div>'
    top = scored[:3]
    items = "".join('<li><b>%s</b>：%.1f 分，%s，Amazon 售价 %s USD，1688 价 ¥%s。</li>' % (
        _e(item["keyword"]), item["score"], _e(item["category"]),
        _num((item.get("market_summary") or {}).get("median_sale_price_usd"), digits=2),
        _num((item.get("supply_candidates") or [{}])[0].get("price_cny"), digits=2),
    ) for item in top)
    return '<div class="alert good"><b>执行摘要</b><ul>%s</ul><p>分数只用于排序，不替代样品、合规、专利和实际利润复核。</p></div>' % items

def _errors(errors: List[Dict[str, Any]]) -> str:
    if not errors:
        return '<p class="fine">本轮未记录接口错误。</p>'
    rows = "".join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
        _e(item.get("keyword")), _e(item.get("stage")), _e(item.get("endpoint")),
        _e(item.get("code")), _e(item.get("message")),
    ) for item in errors[:100])
    return '<div class="table-wrap"><table><thead><tr><th>关键词</th><th>阶段</th><th>接口</th><th>代码</th><th>信息</th></tr></thead><tbody>%s</tbody></table></div>' % rows


def render_html(data: Dict[str, Any], qr_path: Optional[Path] = None) -> str:
    meta = data.get("meta", {})
    run = data.get("run", {})
    stats = run.get("stats", {})
    opportunities = data.get("opportunities", [])
    generated_at = meta.get("generated_at", "未记录")
    data_source = meta.get("data_source", "Sorftime MCP")
    provenance = run.get("provenance", {})
    transport = provenance.get("transport", "未记录")
    mcp_calls = provenance.get("mcp_calls", 0)
    mcp_tools = " / ".join(provenance.get("mcp_tools", []))
    evidence_gate = run.get("evidence_gate", {})
    quota_banner = ""
    if stats.get("quota_errors_total", 0) > 0:
        quota_banner = '<section class="alert bad"><b>%s</b></section>' % _e(quota_notice())
    evidence_banner = (
        '<section class="alert good"><b>证据门 PASS</b> · 记录 %s 条 · 阶段 %s</section>'
        % (_e(evidence_gate.get("record_count", 0)), _e(" / ".join(evidence_gate.get("stages", []))))
        if evidence_gate.get("passed")
        else '<section class="alert bad"><b>证据门 BLOCKED</b> · %s</section>'
        % _e("；".join(evidence_gate.get("errors", ["证据台账未通过"])))
    )
    first_image = ""
    for item in opportunities:
        if item.get("supply_candidates"):
            first_image = item["supply_candidates"][0].get("image_url") or ""
            if first_image:
                break
    opportunity_html = "".join(_opportunity_card(item) for item in opportunities)
    if not opportunity_html:
        opportunity_html = '<div class="empty large">本轮没有可展示的机会卡。</div>'

    return Template("""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>跨境爆品雷达日报</title>
<style>
:root{--ink:#10203f;--muted:#66738a;--line:#dce4f2;--blue:#2563eb;--cyan:#06b6d4;--green:#0f9f6e;--amber:#d97706;--red:#dc2626;--paper:#f3f6fc}
*{box-sizing:border-box}body{margin:0;background:linear-gradient(180deg,#eaf0fb 0,#f7f9fd 360px,#f7f9fd 100%);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;line-height:1.55}
.wrap{max-width:1180px;margin:auto;padding:26px 18px 60px}.hero{position:relative;overflow:hidden;border-radius:24px;padding:32px;background:radial-gradient(circle at 88% 20%,rgba(34,211,238,.34),transparent 34%),linear-gradient(130deg,#0b1732,#172b5c 58%,#3b1d61);color:#fff;box-shadow:0 20px 55px rgba(23,43,92,.22)}
.hero:after{content:"";position:absolute;right:-70px;bottom:-100px;width:300px;height:300px;border:1px solid rgba(255,255,255,.15);border-radius:50%}.hero h1{margin:4px 0 8px;font-size:38px;line-height:1.15}.hero p{margin:4px 0;color:#cbd8ef}.eyebrow{display:inline-flex;border:1px solid rgba(255,255,255,.3);border-radius:999px;padding:3px 11px;font-size:12px;letter-spacing:.08em}
.hero-grid{display:grid;grid-template-columns:1.6fr .7fr;gap:22px;align-items:center}.hero-image{width:100%;height:190px;object-fit:contain;background:#fff;border-radius:18px;padding:8px}.hero-image.placeholder{display:flex;align-items:center;justify-content:center;color:#66738a}
.stats{display:grid;grid-template-columns:repeat(6,1fr);gap:12px;margin:18px 0}.stat{background:#fff;border:1px solid var(--line);border-radius:15px;padding:15px;box-shadow:0 8px 24px rgba(31,61,110,.06)}.stat span,.stat small{display:block;color:var(--muted);font-size:12px}.stat b{display:block;font-size:26px;margin:4px 0}.alert{border-radius:16px;padding:17px 20px;margin:16px 0;border:1px solid}.alert.good{background:#ecfdf5;border-color:#a7f3d0}.alert.warn{background:#fffbeb;border-color:#fde68a}.alert.bad{background:#fef2f2;border-color:#fecaca}.alert ul{margin:8px 0 4px;padding-left:20px}
.opportunity{background:#fff;border:1px solid var(--line);border-radius:20px;padding:22px;margin:20px 0;box-shadow:0 14px 38px rgba(31,61,110,.08)}.opportunity-head{display:flex;justify-content:space-between;gap:20px;align-items:flex-start;border-bottom:1px solid var(--line);padding-bottom:14px}.opportunity-head h2{margin:3px 0;font-size:28px}.opportunity-head p{margin:0;color:var(--muted)}.opportunity .eyebrow{color:var(--blue);border-color:#bfdbfe;background:#eff6ff}.score-box{min-width:160px;text-align:right}.score-box span,.score-box small{display:block;color:var(--muted)}.score-box strong{display:block;font-size:42px;color:var(--blue);line-height:1.1}.decision-panel{display:grid;grid-template-columns:180px 220px 1fr;gap:14px;align-items:center;border-radius:14px;padding:12px 14px;margin:14px 0;border:1px solid}.decision-panel span{display:block;font-size:11px;color:var(--muted)}.decision-panel strong{font-size:19px}.decision-panel ul{margin:0;padding-left:18px;font-size:12px}.decision-panel p{margin:4px 0 0;font-size:12px;color:var(--muted)}.decision-go{background:#ecfdf5;border-color:#a7f3d0}.decision-caution{background:#fffbeb;border-color:#fde68a}.decision-watch{background:#eff6ff;border-color:#bfdbfe}.decision-no{background:#fef2f2;border-color:#fecaca}.decision-blocked{background:#f5f3ff;border-color:#ddd6fe}
.split{display:grid;grid-template-columns:1.35fr .65fr;gap:22px;margin-top:18px}.metric-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}.metric-grid>div{background:var(--paper);border-radius:12px;padding:12px}.metric-grid span{display:block;color:var(--muted);font-size:12px}.metric-grid b{font-size:18px}.supply-hero{display:grid;grid-template-columns:100px 1fr;gap:12px;background:var(--paper);border-radius:14px;padding:12px}.supply-hero p{margin:4px 0;color:var(--muted);font-size:13px}
.hero-img{width:100px;height:100px;object-fit:contain;background:#fff;border-radius:10px}.bar-row{display:grid;grid-template-columns:118px 1fr 72px;align-items:center;gap:10px;margin:8px 0;font-size:13px}.bar{height:10px;background:#e8edf7;border-radius:999px;overflow:hidden}.bar i{display:block;height:100%;border-radius:999px;background:linear-gradient(90deg,var(--blue),var(--cyan))}.bar-row b{text-align:right;font-variant-numeric:tabular-nums}
.profit{display:grid;grid-template-columns:repeat(5,1fr);gap:10px;border-radius:14px;padding:14px;background:var(--paper)}.profit.good{background:#ecfdf5}.profit.warn{background:#fffbeb}.profit.bad{background:#fef2f2}.profit span{display:block;color:var(--muted);font-size:12px}.profit b{font-size:18px}.fine{color:var(--muted);font-size:12px}.scenario-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:10px}.scenario{border-radius:12px;padding:12px;border:1px solid var(--line);background:#fff}.scenario span,.scenario small{display:block;color:var(--muted);font-size:12px}.scenario b{display:block;font-size:18px}.scenario-conservative{border-color:#fecaca}.scenario-base{border-color:#bfdbfe}.scenario-optimistic{border-color:#a7f3d0}
.product-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:14px}.product-card{display:grid;grid-template-columns:126px 1fr;border:1px solid var(--line);border-radius:15px;overflow:hidden;background:#fff}.product-img{width:126px;height:100%;min-height:155px;object-fit:contain;background:#f7f9fd;padding:8px}.placeholder{display:flex;align-items:center;justify-content:center;color:#94a3b8;font-size:12px}.product-body{padding:12px}.product-body h4{margin:5px 0;font-size:15px}.store{margin:0 0 9px;color:var(--muted);font-size:12px}.product-metrics{display:flex;flex-wrap:wrap;gap:5px 10px;font-size:12px;color:var(--muted)}.product-metrics b{color:var(--ink)}.tag{display:inline-block;background:#eef4ff;color:#315b9b;border-radius:999px;padding:2px 7px;margin:0 4px 3px 0;font-size:11px}a{color:var(--blue);text-decoration:none}a:hover{text-decoration:underline}.product-body>a{display:inline-block;margin-top:10px;font-size:13px;font-weight:600}
.table-wrap{overflow:auto}table{width:100%;border-collapse:collapse;background:#fff;border-radius:14px;overflow:hidden;font-size:12px}th,td{padding:9px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}th{background:#14264d;color:#fff}.muted{color:var(--muted)}.empty{padding:18px;border:1px dashed #cbd5e1;border-radius:12px;color:var(--muted);background:#fbfcff}.empty.large{padding:50px;text-align:center}.footer{display:grid;grid-template-columns:1fr 150px;gap:20px;align-items:center;margin-top:26px;background:#0d1830;color:#d9e4f8;border-radius:20px;padding:22px}.footer a{color:#7dd3fc}.qr{width:128px;height:128px;object-fit:contain;background:#fff;border-radius:12px;padding:7px}.qr.placeholder{display:flex;align-items:center;justify-content:center;color:#334155;font-size:12px;text-align:center}.source{font-size:12px;color:#9fb0ca}
@media(max-width:900px){.stats{grid-template-columns:repeat(2,1fr)}.hero-grid,.split{grid-template-columns:1fr}.product-grid{grid-template-columns:1fr}.profit{grid-template-columns:repeat(2,1fr)}.decision-panel{grid-template-columns:1fr}}@media(max-width:560px){.wrap{padding:12px 10px 40px}.hero{padding:22px}.hero h1{font-size:30px}.opportunity{padding:15px}.opportunity-head{display:block}.score-box{text-align:left;margin-top:10px}.metric-grid{grid-template-columns:repeat(2,1fr)}.bar-row{grid-template-columns:92px 1fr 60px}.product-card{grid-template-columns:96px 1fr}.product-img{width:96px}.footer{grid-template-columns:1fr}.qr{justify-self:end}}
</style>
</head>
<body><div class="wrap">
  <header class="hero"><div class="hero-grid"><div><span class="eyebrow">SORFTIME · EVIDENCE-GATED SOURCING</span><h1>跨境爆品雷达 v4.3.0</h1><p>Amazon 市场 × 1688 供应链 × 按词证据门 × 合格供应商绑定 × 三档利润</p><p>数据时间：$generated_at · Amazon domain $market_domain · 1688 domain $supply_domain</p><p>数据源：$data_source · 传输：$transport · MCP 调用：$mcp_calls</p><p class="source">$currency_note</p><p class="source">MCP 工具：$mcp_tools</p></div><div>$hero_image</div></div></header>
  <section class="stats">$stats_cards</section>
  $evidence_banner
  $quota_banner
  $summary
  <section>$opportunities</section>
  <section class="opportunity"><h2>运行与错误明细</h2><p class="fine">$quality_note</p><p class="fine">空结果会单独统计，接口失败会保留错误码和信息；两者不会混为一谈。</p>$errors</section>
  <footer class="footer"><div><h3>Sorftime 数据服务</h3><p>数据由 Sorftime 提供。报告中的评分和利润为规则计算/估算，需结合样品、合规、专利与真实物流报价复核。</p><p>数据由 Sorftime 提供；报告中的评分和利润为规则计算/估算，需结合样品、合规、专利与真实物流报价复核。</p></div></footer>
</div></body></html>""").safe_substitute(
        generated_at=_e(generated_at),
        data_source=_e(data_source),
        transport=_e(transport),
        mcp_calls=_e(mcp_calls),
        mcp_tools=_e(mcp_tools or "未记录"),
        market_domain=_e(meta.get("market_domain", 1)),
        supply_domain=_e(meta.get("supply_domain", 601)),
        currency_note=_e(meta.get("currency_note", "Amazon USD；1688 CNY；销量口径分开。")),
        hero_image=_image_tag(first_image, "本轮核心商品主图", "hero-image") if first_image else '<div class="hero-image placeholder">本轮暂无商品主图</div>',
        stats_cards=_stats_cards(stats, opportunities),
        evidence_banner=evidence_banner,
        quota_banner=quota_banner,
        summary=_summary(opportunities, run),
        opportunities=opportunity_html,
        errors=_errors(run.get("errors", [])),
        quality_note="相关性过滤：Amazon 剔除 %s 条，1688 剔除 %s 条；Amazon 相关性为空 %s 个关键词，1688 相关性为空 %s 个关键词。" % (
            _num(stats.get("market_relevance_dropped")),
            _num(stats.get("supply_candidates_dropped_irrelevant")),
            _num(stats.get("market_relevance_empty")),
            _num(stats.get("supply_relevance_empty")),
        ),
    )
