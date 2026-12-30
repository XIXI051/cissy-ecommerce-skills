# 跨境爆品雷达 v4.3 全流程

## 1. 流程总览

| 阶段 | 当前实现 | 出口 | 硬闸门 |
|---|---|---|---|
| G0 任务定义 | 关键词与 Amazon 对应词 | 目标任务 | 无对应词不跑 |
| G1 行为信号 | 暂未自动纳入 | 后续接 VOC | 不伪造需求 |
| G2 市场验证 | MCP Amazon 搜索 + 相关性清洗 | 市场摘要 | 无有效样本则不算分 |
| G3 供应链 | MCP 1688 搜索、详情、SKU | 候选与供应商分 | 搜索价不等于采购价 |
| G4 证据/利润 | 证据台账 + 三档利润 + 合格供应商绑定 | decision-grade 台账 | 利润依据必须来自实际参与决策的合格供应商 |
| G5 规格合格 | 人工规格优先；否则 Amazon/1688 自动重量规格 | `LEAD_ONLY / NOT_QUALIFIED / QUALIFIED_FOR_PROFIT` | 包装尺寸与展开尺寸不直接硬比较 |
| G6 风险闸门 | MCP 专利关键词检索 + 合规字段 | `CAUTION / NO_GO` | 关键词命中需人工看图/PDF/权利要求；无命中仍需图片检索 |
| G7 决策 | Go/Caution/Watchlist/No-Go | 决策对象 | 没有合格供应商不得 GO |
| G8 上架/广告 | 下游 Skill | 后续 | 本轮不生成 |
| G9 监控 | `watchlist.json` | 触发条件与下一步 | 必须持续复核 |

## 2. 规格文件

`supplier_specs.json` 顶层按中文供给词分组：

```json
{
  "瑜伽垫": {
    "required": {
      "weight_kg": {"value": 1.05, "tolerance": 0.1},
      "moq_max": 100,
      "service_score_min": 4.0,
      "sku_name_contains": ["瑜伽垫", "TPE"],
      "drop_shipping": true
    },
    "candidate_evidence": {
      "584900658748": {
        "weight_kg": 1.05,
        "material_text": "TPE 瑜伽垫"
      }
    },
    "risk": {
      "patent_status": "not_run",
      "compliance_docs": false,
      "confirmed_by": null
    }
  }
}
```

支持的核心要求：

- `weight_kg`：数值 + 容差。
- `dimensions_cm`：三边尺寸 + 容差，必须来自候选证据。
- `moq_max`：最大起订量。
- `service_score_min`、`sales_30d_min`、`repurchase_rate_min`：数值下限。
- `sku_name_contains`、`material_contains`：文字必须包含全部词。
- `pack_count`：必须为正整数。
- `drop_shipping`：严格布尔，不明确则为 `LEAD_ONLY`。

规格文件只接受人工/可追溯的候选证据，不能用搜索标题自动补成“已确认”。

没有 `--spec-file` 时，系统会用 Amazon 有效样本重量中位数与 1688 SKU 重量生成 `auto_market_spec`，仅用于初筛。该结果不取代人工样品确认。

自动规格还会从重复出现的标题中提取材质、功能词和包装数量。任何一项不匹配都可能把候选降为 `LEAD_ONLY` 或 `NOT_QUALIFIED`。

## 3. 决策状态

| 状态 | 含义 | 允许动作 |
|---|---|---|
| `GO_CANDIDATE` | 证据、规格、利润、专利、合规全通过 | 进入样品验证，不是采购授权 |
| `CAUTION` | 有机会但存在待解除风险 | 小范围验证、补证据 |
| `WATCHLIST` | 市场机会存在但没有合格供应商 | 继续找货/补规格 |
| `NO_GO` | 利润为负或已确认高风险 | 不进入采购 |
| `BLOCKED_EVIDENCE` | 台账缺失、哈希失败或阶段不全 | 修复数据后重跑 |

## 4. 证据台账

每条记录包含：

- `tool / stage / channel / params`
- `observed_at / recorded_at`
- `payload / payload_sha256`
- `evidence_type`
- `derived_from / formula`（仅 derived）

进入决策前必须校验：

```text
G2 市场 + G3 供应链 + G4 利润
```

空数据只能记为 `missing`，不能用来证明“没有风险”或“没有机会”。

## 5. Watchlist

`watchlist.json` 只收录 `WATCHLIST` 和 `CAUTION` 商品，包含：

- 缺失证据
- 下一步动作
- 监控触发条件

本轮不自动发送供应商询盘，也不自动创建采购单。

## 5.1 三档利润

- 保守：更高广告、退货、仓储、关税和汇损缓冲。
- 基准：使用用户配置的默认费率。
- 乐观：较低费率，仅用于上限参考。

决策使用保守情景净利率，不使用乐观情景放行。

证据门按关键词独立验证；批量任务中某个关键词缺 G2/G3/G4 时，只阻断该关键词。

## 6. 专利与供应商行动

专利关键词检索：

```bash
python3.12 baopin_radar.py ... --patent-top 5 --patent-country US
```

系统会记录 G6 证据和命中清单，但不会自动判定侵权。`supplier_action_plan.json` 为每个非 NO-GO 机会生成前三个候选的报价、样品、质检、物流和合规行动项，`auto_send=false`。

## 6. 参考 Skill

- `amz-supply-chain`：证据台账、供应商合格门、货源对比评分。
- `amz-fullchain-jtbd`：G0-G9 阶段、Go/Caution/No-Go、监控交接。
- `amz-profit-calc`：费用后贡献与经营贡献分层。
- `sorftime-patent-risk`：专利初筛边界。
- `sorftime-seller-agent`：MCP 工具与 Schema。
