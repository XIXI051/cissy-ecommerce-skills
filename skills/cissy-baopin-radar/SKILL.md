---
name: cissy-baopin-radar
slug: cissy-baopin-radar
displayName: "Cissy·跨境爆品雷达"
version: 4.3.0
summary: "基于 Sorftime MCP 的跨境爆品选品闭环：Amazon 市场发现、1688 找货、按词证据门、规格与供应商合格门、三档利润、专利门与 Go/No-Go 决策。"
license: Proprietary
description: "用 Sorftime MCP 完成跨境爆品选品决策闭环：Amazon 市场端发现候选、1688 供应链找货与供应商对比、按关键词证据门校验、规格合格门、三档利润测算、专利关键词门与 Watchlist/Go/No-Go 决策。当用户要做跨境选品、爆品挖掘、1688 找货比价、供应商筛选、利润测算、专利初筛或选品机会评分时使用。"
---
# 跨境爆品雷达 v4.3.0

## 目标

把“关键词扫描”升级为可审计的供应链决策闭环：**Amazon 市场发现 → 1688 找货 → 证据落账 → 结构化筛选 → 供应商对比 → 目标规格合格门 → 利润情景 → 决策闸门 → Watchlist/HTML/JSON**。

不做自动下单、付款、询盘或供应商承诺。任何评分、汇率、头程、佣金和利润都不得冒充平台原始数据。

## 卖家三选一

1. **候选池**：按优先级输出通过 MOQ、库存、服务分筛选的 1688 候选。
2. **Top 打法卡**：对每个关键词的 Top 候选展示市场容量、竞争、供应链、利润和差异化。
3. **日报**：生成中文单文件 HTML + 机器可读 JSON，默认执行这一项。

## 数据链路

1. **Amazon 市场端**：`ProductSearchFromName`，domain 1（默认 US）。
   - MCP 实际工具：`product_search_from_name`。
   - 使用 Amazon `ListingSalesVolumeOfMonth`、`SalesPrice`、`FbaFee`、`RatingsCount`、`Ratings` 等字段。
   - MCP 价格已是 USD 主单位，不再按“分”重复换算。
2. **1688 供应链搜索**：`ProductSearchFromName`，domain 601。
   - MCP 实际工具：`ali1688_similar_product`。
   - 不按标题中是否含“跨境专供/外贸”筛选。
   - 使用采购价、近30天供应端销量、服务分、复购率、SKU 数、库存、起订量、代发标记、供应商/商品标签。
3. **相关性闸门**：Amazon 和 1688 都先按标题包含词/排除词清洗，再进入筛选和评分；不把模糊搜索返回的错配商品计入市场容量或供应质量。
4. **Top 候选详情**：`ali1688_product_request`，补全 1688 商品详情。
5. **SKU 与履约验证**：`ali1688_product_variations`，补全 SKU 价格、库存、重量和包装尺寸。
6. **来源证明**：JSON 的 `run.provenance` 记录 MCP transport、调用次数和实际工具名；HTML 头部同步展示。
7. **证据台账**：每次 MCP 搜索、详情、SKU 与利润计算写入 `evidence.jsonl`，记录工具、参数、时间与 `payload_sha256`。决策前执行阶段与篡改校验。
8. **供应商合格门**：搜索价不是可采购成本。未提供目标规格时只能是 `LEAD_ONLY`；规格明确不匹配为 `NOT_QUALIFIED`；全部必需规格通过才是 `QUALIFIED_FOR_PROFIT`。
9. **自动规格**：无人工规格文件时，用 Amazon 观测重量中位数与 1688 SKU 重量生成 `auto_market_spec` 初筛档；包装尺寸和展开尺寸语义不同，不直接硬比较。
10. **专利门**：`--patent-top N` 对评分 Top N 执行 MCP `patent_search_from_keyword`，命中后只能进入人工复核；关键词无命中仍要补图片检索。
11. **行动单**：生成样品申请、正式报价、质检、物流和合规字段，`auto_send=false`，不自动联系供应商。

## 硬口径：两个销量必须分开

- `Amazon 近30天销量（估算）`：Amazon 市场端 `ListingSalesVolumeOfMonth` 汇总。
- `1688 近30天供应端销量`：1688 商品 `SalesOf30d`，仅代表供应端历史成交信号。
- 两者不得相加、替代或共用“月销量”标签。

## 评分规则

100 分制，仅用于候选排序：

| 维度 | 分值 | 主要输入 |
|---|---:|---|
| 市场需求 | 25 | Amazon 样本近30天销量 |
| 竞争可进入性 | 20 | 评论门槛、Top10 销量集中度 |
| 供应链质量 | 20 | 候选数、服务分、复购率、MOQ、库存、代发、标签 |
| 利润空间 | 20 | 售价、采购价、FBA、佣金、头程估算 |
| 上新及差异化 | 10 | SKU、评价、供应商标签、价格带宽 |
| 数据完整性 | 5 | 关键字段覆盖，不补分 |

规则：缺数据只降低置信度，不随机补分。市场或供应任一端无有效数据时不输出总分。高置信度还要求 Amazon 有效样本 ≥20、1688 有效候选 ≥2；否则最高只给中/低置信度。

机会评分和供应商分必须分开：

- **机会评分**：市场值不值得看。
- **供应商分**：价格、资质、服务、稳定性、物流、代发六维线索质量。
- **规格合格门**：候选是否真的符合目标商品。
- **最终决策**：`GO_CANDIDATE / CAUTION / WATCHLIST / NO_GO / BLOCKED_EVIDENCE`。

P0 规则：利润必须绑定实际参与决策的合格供应商。若没有合格供应商，只能输出参考利润；若存在合格供应商，利润必须使用合格供应商中供应商分最高者，并记录 `profit_basis_product_id`。

证据门必须按关键词独立校验 G2/G3/G4；不能用一个关键词的成功记录覆盖另一个关键词的数据缺口。

利润必须同时输出保守 / 基准 / 乐观三档，决策使用保守情景净利率。

自动规格从重量扩展到包装数量、材质和功能词；尺寸只用于物流参考，不把 Amazon 包装尺寸与 1688 展开尺寸直接硬比较。

没有合格供应商、专利筛查、合规文件或完整证据时，不得输出正式 GO。

## 运行

默认使用 `keywords.csv`，其中包含中文供给词、Amazon 英文词、类目、人工优先级、相关性包含/排除词和可选 1688 搜索别名。

```bash
python3.12 baopin_radar.py \
  --keywords-file keywords.csv \
  --spec-file supplier_specs.json \
  --output-dir output \
  --detail-top 3 \
  --data-source mcp \
  --mcp-pages 3 \
  --patent-top 5 \
  --evidence-ledger output/evidence.jsonl \
  --watchlist-out output/watchlist.json \
  --action-plan-out output/supplier_action_plan.json \
  --max-moq 100 \
  --min-stock 100 \
  --min-service-score 4.0 \
  --exchange-rate 7.2
```

冒烟验证单个关键词：

```bash
python3.12 baopin_radar.py \
  --keywords-file keywords.csv \
  --keyword 瑜伽垫 \
  --detail-top 3 \
  --output-dir output/smoke-yoga-mat
```

测试：

## 环境变量

| 变量 | 用途 | 默认 |
|---|---|---|
| `SORFTIME_MCP_KEY` | Sorftime MCP Account-SK，必填 | 无；缺失即失败 |
| `SORFTIME_MCP_URL` | Sorftime MCP 地址 | `https://mcp.sorftime.com` |
| `BAOPIN_OUTPUT_DIR` | 输出目录 | 项目 `output/` |
| `BAOPIN_EXCHANGE_RATE` | USD/CNY 估算汇率 | `7.2` |
| `BAOPIN_REFERRAL_RATE` | Amazon 佣金估算比例 | `0.15` |
| `BAOPIN_FIRST_LEG_USD` | 单件头程估算 | `1.2` |

`--data-source` 默认 `mcp`。只有显式传 `--data-source cli` 才使用旧 CLI 兼容层；MCP 失败或 Key 缺失时禁止静默回退 CLI。

## 错误与空结果

- `Code=11` 或成功响应空列表：计为“空结果”，不计接口错误。
- 搜索成功但被相关性闸门全部剔除：状态为 `partial`，不会当作“没有爆品”。
- 库存/服务分为 0 或缺失：视为未知，不用 0 强行淘汰；由数据完整性降低置信度。
- 网络/MCP 异常、JSON-RPC 错误：重试后记录关键词、阶段、工具、错误码与信息。
- 额度不足码（4 / 402 / 500 / 502 / 694）：停止重试，保留失败报告。
- 全部接口失败：日报仍生成，但状态为 `failed`，退出码 2，绝不显示为“今日无爆品”。

## 输出

- `爆品雷达数据.json`：机会、候选、供应商分、规格检查、利润假设、决策、错误、统计与 `run.provenance`。
- `evidence.jsonl`：逐条 MCP 证据与 SHA-256。
- `watchlist.json`：Watchlist/Caution 商品的缺失证据、下一步动作和监控触发条件。
- `supplier_action_plan.json`：样品/报价/质检/物流/合规人工行动单，不会自动发送。

详细阶段、规格文件格式和决策规则见 [docs/full-flow.md](docs/full-flow.md)，示例见 [supplier_specs.example.json](supplier_specs.example.json)。

## 安全边界

- 不自动下单、付款、询盘或发送供应商消息。
- 不把“供应商标签”当成质量认证保证。
- 不跳过样品、质检、合规、专利和真实物流报价。
- 报告中的利润和评分均为决策辅助，不是收益承诺。
- `GO_CANDIDATE` 只表示可进入样品验证，不是采购授权。
