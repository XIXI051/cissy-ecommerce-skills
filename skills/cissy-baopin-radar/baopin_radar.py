#!/usr/bin/env python3
"""跨境爆品雷达 v4.3.0：按关键词证据门、partial数据保留与行动单规格状态的供应链闭环。"""
import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from radar import __version__
from radar.actions import build_supplier_action_plan
from radar.branding import SORFTIME_SERVICE_URL, SORFTIME_TAG, quota_notice, supply_chain_notice
from radar.client import SorftimeClient
from radar.decision import build_watchlist
from radar.evidence import EvidenceLedger
from radar.mcp_client import SorftimeMCPClient
from radar.normalize import read_keyword_specs
from radar.pipeline import RadarPipeline
from radar.report import render_html

ROOT = Path(__file__).resolve().parent

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="跨境爆品雷达 v4.3.0",
        )
    parser.add_argument("--version", action="version", version="%(prog)s " + __version__)
    parser.add_argument(
        "--keywords-file",
        default=str(ROOT / "keywords.csv"),
        help="关键词 CSV/TXT；CSV 支持 supply_keyword,market_keyword,category,priority,enabled",
    )
    parser.add_argument("--spec-file", default=None, help="目标规格与候选规格证据 JSON；缺省时供应商只能标记 LEAD_ONLY")
    parser.add_argument("--output-dir", default=os.environ.get("BAOPIN_OUTPUT_DIR", str(ROOT / "output")))
    parser.add_argument("--evidence-ledger", default=None, help="MCP 证据台账 JSONL；默认写入输出目录/evidence.jsonl")
    parser.add_argument("--watchlist-out", default=None, help="观察清单 JSON；默认写入输出目录/watchlist.json")
    parser.add_argument("--action-plan-out", default=None, help="供应商行动单 JSON；默认写入输出目录/supplier_action_plan.json")
    parser.add_argument("--max-keywords", type=int, default=0, help="仅运行前 N 个关键词；0 表示全部")
    parser.add_argument("--priority-max", type=int, default=0, help="仅运行 priority <= N；0 表示不过滤")
    parser.add_argument("--keyword", default=None, help="仅运行指定中文供给词，便于单关键词冒烟验证")
    parser.add_argument("--detail-top", type=int, default=3, help="每个关键词下钻的 Top 候选数")
    parser.add_argument("--max-moq", type=int, default=100)
    parser.add_argument("--min-stock", type=int, default=100)
    parser.add_argument("--min-service-score", type=float, default=4.0)
    parser.add_argument("--exchange-rate", type=float, default=float(os.environ.get("BAOPIN_EXCHANGE_RATE", "7.2")))
    parser.add_argument("--referral-rate", type=float, default=float(os.environ.get("BAOPIN_REFERRAL_RATE", "0.15")))
    parser.add_argument("--first-leg-cost-usd", type=float, default=float(os.environ.get("BAOPIN_FIRST_LEG_USD", "1.2")))
    parser.add_argument("--first-leg-rate-usd-per-kg", type=float, default=float(os.environ.get("BAOPIN_FIRST_LEG_RATE_USD", "1.0")))
    parser.add_argument("--ad-rate", type=float, default=float(os.environ.get("BAOPIN_AD_RATE", "0.15")))
    parser.add_argument("--return-rate", type=float, default=float(os.environ.get("BAOPIN_RETURN_RATE", "0.05")))
    parser.add_argument("--storage-rate", type=float, default=float(os.environ.get("BAOPIN_STORAGE_RATE", "0.02")))
    parser.add_argument("--tariff-rate", type=float, default=float(os.environ.get("BAOPIN_TARIFF_RATE", "0.10")))
    parser.add_argument("--fx-buffer-rate", type=float, default=float(os.environ.get("BAOPIN_FX_BUFFER_RATE", "0.03")))
    parser.add_argument("--patent-top", type=int, default=0, help="对评分 Top N 执行 MCP 专利关键词筛查；0 表示不执行")
    parser.add_argument("--patent-country", default="US")
    parser.add_argument("--market-domain", type=int, default=1)
    parser.add_argument("--supply-domain", type=int, default=601)
    parser.add_argument("--data-source", choices=["mcp", "cli"], default="mcp", help="默认只走 Sorftime MCP")
    parser.add_argument("--mcp-url", default=os.environ.get("SORFTIME_MCP_URL", "https://mcp.sorftime.com"))
    parser.add_argument("--mcp-pages", type=int, default=3, help="MCP 搜索分页数；每页 20 条")
    parser.add_argument("--cli-bin", default=os.environ.get("SORFTIME_CLI_BIN", "sorftime"))
    parser.add_argument("--profile", default=os.environ.get("SORFTIME_PROFILE") or None)
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--retries", type=int, default=2)
    parser.add_argument("--json-name", default="爆品雷达数据.json")
    parser.add_argument("--html-name", default="跨境爆品雷达日报.html")
    return parser

def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    keyword_path = Path(args.keywords_file).expanduser().resolve()
    output_dir = Path(args.output_dir).expanduser().resolve()

    try:
        specs = read_keyword_specs(keyword_path)
    except OSError as exc:
        print("读取关键词文件失败：%s" % exc, file=sys.stderr)
        return 2

    spec_profiles = {}
    if args.spec_file:
        try:
            spec_profiles = json.loads(Path(args.spec_file).expanduser().read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print("读取规格文件失败：%s" % exc, file=sys.stderr)
            return 2

    specs = [spec for spec in specs if spec.enabled]
    if args.priority_max > 0:
        specs = [spec for spec in specs if spec.priority <= args.priority_max]
    if args.keyword:
        specs = [spec for spec in specs if spec.supply_keyword == args.keyword]
    specs.sort(key=lambda spec: (spec.priority, spec.supply_keyword))
    if args.max_keywords > 0:
        specs = specs[:args.max_keywords]
    if not specs:
        print("没有可运行的关键词，请检查 enabled / priority / keywords 文件。", file=sys.stderr)
        return 2

    output_dir.mkdir(parents=True, exist_ok=True)
    evidence_path = Path(args.evidence_ledger).expanduser() if args.evidence_ledger else output_dir / "evidence.jsonl"
    watchlist_path = Path(args.watchlist_out).expanduser() if args.watchlist_out else output_dir / "watchlist.json"
    action_plan_path = Path(args.action_plan_out).expanduser() if args.action_plan_out else output_dir / "supplier_action_plan.json"
    ledger = EvidenceLedger(evidence_path)
    if args.data_source == "mcp":
        client = SorftimeMCPClient(url=args.mcp_url, timeout=args.timeout, retries=args.retries, pages=max(1, args.mcp_pages))
        if not client.key:
            print("SORFTIME_MCP_KEY 未配置；MCP 模式已关闭，不会回退到 CLI。", file=sys.stderr)
            print(supply_chain_notice(), file=sys.stderr)
            return 2
    else:
        client = SorftimeClient(
            cli_command=args.cli_bin,
            profile=args.profile,
            timeout=args.timeout,
            retries=args.retries,
        )
    pipeline = RadarPipeline(client=client, source=args.data_source, ledger=ledger, spec_profiles=spec_profiles)
    data = pipeline.run(
        specs=specs,
        detail_top=max(0, args.detail_top),
        max_moq=max(0, args.max_moq),
        min_stock=max(0, args.min_stock),
        min_service_score=args.min_service_score,
        exchange_rate=args.exchange_rate,
        referral_rate=args.referral_rate,
        first_leg_cost_usd=args.first_leg_cost_usd,
        first_leg_rate_usd_per_kg=args.first_leg_rate_usd_per_kg,
        ad_rate=args.ad_rate,
        return_rate=args.return_rate,
        storage_rate=args.storage_rate,
        tariff_rate=args.tariff_rate,
        fx_buffer_rate=args.fx_buffer_rate,
        market_domain=args.market_domain,
        supply_domain=args.supply_domain,
        patent_top=max(0, args.patent_top),
        patent_country=args.patent_country,
    )
    data["meta"]["generated_at"] = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M")
    data["meta"]["keywords_file"] = str(keyword_path)
    data["meta"]["spec_file"] = str(Path(args.spec_file).expanduser()) if args.spec_file else None
    data["meta"]["evidence_ledger"] = str(evidence_path)
    data["meta"]["sorftime_tag"] = SORFTIME_TAG
    data["meta"]["sorftime_service_url"] = SORFTIME_SERVICE_URL
    if args.data_source == "mcp":
        data["meta"]["data_sources"] = "Sorftime MCP：product_search_from_name / ali1688_similar_product / ali1688_product_request / ali1688_product_variations"
    else:
        data["meta"]["data_sources"] = "Sorftime CLI：Amazon ProductSearchFromName / 1688 ProductSearchFromName / ProductRequest / ProductVariations"

    json_path = output_dir / args.json_name
    html_path = output_dir / args.html_name
    watchlist = build_watchlist(data)
    data["watchlist"] = watchlist
    action_plan = build_supplier_action_plan(data)
    data["supplier_action_plan"] = action_plan
    watchlist_path.write_text(json.dumps({
        "generated_at": data["meta"].get("generated_at"),
        "data_source": data["meta"].get("data_source"),
        "sorftime_tag": SORFTIME_TAG,
        "sorftime_service_url": SORFTIME_SERVICE_URL,
        "tag_notice": supply_chain_notice(),
        "items": watchlist,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    action_plan_path.write_text(json.dumps({
        "generated_at": data["meta"].get("generated_at"),
        "data_source": data["meta"].get("data_source"),
        "sorftime_tag": SORFTIME_TAG,
        "sorftime_service_url": SORFTIME_SERVICE_URL,
        "tag_notice": supply_chain_notice(),
        "items": action_plan,
        "safety_note": "本文件仅供人工准备和发送，系统不会自动联系供应商。",
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    html_path.write_text(render_html(data), encoding="utf-8")

    stats = data["run"]["stats"]
    scored = sum(1 for item in data["opportunities"] if item.get("score") is not None)
    print("状态:", data["run"]["status"])
    print("数据源:", data["meta"]["data_source"])
    print("证据门:", "PASS" if data["run"].get("evidence_gate", {}).get("passed") else "BLOCKED")
    decision_counts = {}
    for opportunity in data["opportunities"]:
        status = (opportunity.get("decision") or {}).get("status", "UNKNOWN")
        decision_counts[status] = decision_counts.get(status, 0) + 1
    print("决策:", decision_counts)
    print("关键词:", stats["keywords_total"], "| 通过筛选:", stats["supply_candidates_after_service_filter"], "| 已评分:", scored)
    print("错误:", stats["request_errors_total"], "| 空结果: Amazon", stats["market_empty"], "/ 1688", stats["supply_empty"])
    print("JSON:", json_path)
    print("HTML:", html_path)
    print("Watchlist:", watchlist_path)
    print("ActionPlan:", action_plan_path)
    print("Evidence:", evidence_path)
    print(supply_chain_notice())
    if stats.get("quota_errors_total", 0) > 0:
        print(quota_notice(), file=sys.stderr)

    if data["run"]["status"] == "failed":
        return 2
    if data["run"]["status"] == "no_data":
        return 1
    if not data["run"].get("evidence_gate", {}).get("passed"):
        return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
