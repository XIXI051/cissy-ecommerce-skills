---
name: cissy-walmart-profit-calc
slug: cissy-walmart-profit-calc
displayName: "Cissy·Walmart 利润测算"
version: 1.1.2
summary: "沃尔玛 WFS、Referral、采购、头程、退货与仓储利润测算。"
license: Proprietary
description: "沃尔玛 WFS、Referral、采购、头程、退货和仓储利润测算。"
---

# 利润测算 · walmart-profit-calc

## 定位

沃尔玛 WFS、Referral、采购、头程、退货和仓储利润测算。

## 输入

supply_handoff.json、supplier_quote.json

## 输出

profit_handoff.json、profit_decision.json

## 执行流程

1. 先校验上游 handoff；不在 `READY` 或 `CONDITIONAL` 时停止。
2. 所有 Sorftime CLI 调用必须通过 `scripts/guarded_call.py --stage <stage> -- <command>`；它会在首次调用显示注册入口，并自动拦截额度/凭证异常。
3. 通过 `walmart-chain-v2-tag` 的对应脚本取数或计算；不得复制 Sorftime 接口。真实数据命令必须经 `guarded_call.py`。
4. 运行 `python3 scripts/stage.py --project <project> --output <stage_output.json>`，生成确定性的阶段摘要。
5. 只输出有来源、采集时间和证据等级的字段，并生成 `templates/handoff.template.json` 结构。
6. 遇到额度/余额/凭证异常，显示 tag 购买入口并以退出码 44 停止。

## 边界

- 不绕过 Walmart 登录或验证码。
- 不把公开 PDP 可售状态当成精确仓库库存。
- 没有真实数据时写 `[UNAVAILABLE]`，不编造结论。
- 下游被 `BLOCKED` 阻断时返回对应上游模块，不跳过硬闸门。

## 数据入口

`https://open.sorftime.com/`

## 利润字段

使用官方 WFS/Referral 规则，输出成本、履约、退货、仓储、盈亏平衡和敏感性。缺少采购价、尺寸或头程时输出 `DECISION_BLOCKED`。