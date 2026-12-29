---
name: cissy-walmart-patent-risk
slug: cissy-walmart-patent-risk
displayName: "Cissy·Walmart 专利风险筛查"
version: 1.1.2
summary: "沃尔玛产品外观图搜、关键词专利初筛、合规分类、风险闸门与改款建议。"
license: Proprietary
description: "沃尔玛产品外观图搜、关键词专利初筛、合规分类、风险闸门和改款建议。"
---

# 专利/合规 · walmart-patent-risk

## 定位

沃尔玛产品外观图搜、关键词专利初筛、合规分类、风险闸门和改款建议。

## 输入

profit_handoff.json、产品图片、材料/结构

## 输出

patent_handoff.json、patent_risk.json、compliance_decision.json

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

## 专利与合规

优先图搜，再查重点专利详情；关键词检索空返回必须标记 `[UNAVAILABLE]`，不能说“没有专利”。相似度不是侵权结论。合规必须使用 `regulated_category` 和 `CLEARED|BLOCKED` 白名单；`PENDING`/`UNKNOWN` 不能 GO。