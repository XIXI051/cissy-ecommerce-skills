# 1688 供应链筛选与 SKU 验证 SOP

## 1. 搜索不是选品

`ProductSearchFromName` 只负责找货。禁止用标题是否含“跨境专供、外贸、出口、Amazon”等字样决定是否入选，因为这些词不是供应能力字段。

模糊搜索会返回错配商品。v3.1 在筛选前执行相关性闸门：

- `supply_match_terms`：中文标题必须命中的商品词，可填多个同义词，用 `|` 分隔。
- `supply_exclude_terms`：排除宠物款、配件、包装耗材等错配词。
- `supply_search_keyword`：可选。用更具体的 1688 搜索别名，例如“帐篷”用“户外帐篷”、“宠物窝”用“狗窝”。
- Amazon 侧对应使用 `market_match_terms` 和 `market_exclude_terms`。

优先使用结构化数据：

| 字段（实际返回） | 用途 |
|---|---|
| `Price` | 当前采购价，CNY |
| `WholesalePriceRange` | 阶梯价与采购数量 |
| `MinOrderQuantity` | 起订量 |
| `SalesOf30d` | 1688 近30天供应端销量 |
| `RepurchaseRate` | 复购率 |
| `ServiceScore` / `ServiceScoreDetail` | 综合服务分与分项体验 |
| `StockCount` | 商品库存 |
| `SkuCount` | SKU 数 |
| `IsDropShipping` | 是否支持一件代发 |
| `SellerIdentities` / `OfferIdentities` | 供应商/商品标签 |
| `ShippingOrigin` / `ShippingTime` | 发货地与时效 |
| `Photo` / `Url` / `ProductId` | 主图、链接、去重键 |

注意：`ServiceScoreDetail` 与 `WholesalePriceRange` 在实测返回中已是对象数组；仍应兼容字段大小写和 JSON 字符串。

## 2. 初筛顺序

1. 丢弃空 `ProductId` 和无效价格。
2. 以 `ProductId` 去重，保留全部关键词命中。
3. 按 `MinOrderQuantity`、`StockCount`、`ServiceScore` 做硬筛选。
4. 对通过初筛的候选按供应质量排序。
5. 每个关键词只对 Top N 调详情和 SKU，控制额度。

建议默认值：MOQ ≤ 100、库存 ≥ 100、服务分 ≥ 4.0。它们是可配置经营阈值，不是 Sorftime 官方推荐值。

库存 `0` 和缺失通常代表字段不可用，不能直接当作真实零库存；系统会按“未知”保留候选，并降低数据完整性/置信度。真实 SKU 库存仍以 `ProductVariations` 复核。

## 3. 详情与 SKU 下钻

### ProductRequest

请求：

```bash
sorftime api ProductRequest '{"ProductId":"584900658748"}' --domain 601
```

重点核对：采购价、阶梯价、MOQ、库存、服务分、复购率、发货地、标签、商品链接。

### ProductVariations

请求：

```bash
sorftime api ProductVariations '{"ProductId":"584900658748"}' --domain 601
```

重点核对：

- `SkuName`：规格是否与 Amazon 目标商品一致。
- `Price` / `OfferPrice`：批发价与代发价。
- `Stock`：SKU 级库存。
- `Weight` / `Length` / `Width` / `Height`：头程与 FBA 测算输入。
- `PkgSizeSource`：包装数据来源，需警惕商家自填误差。

## 4. 供应商风险清单

- **主体核验**：店铺主体、工厂/贸易商属性、经营年限、经营范围。
- **报价核验**：阶梯价是否含税、包装费、定制费、运费。
- **质量核验**：样品、质检报告、材料/尺寸/重量一致性、批次波动。
- **履约核验**：现货库存、旺季产能、发货时效、断货和补货周期。
- **代发核验**：是否真一件代发、面单限制、售后责任、退换货政策。
- **合规核验**：目标站点认证、标签、专利、版权、平台禁限售。

标签只能作为线索，不能替代证据。

## 5. 利润情景

至少拆成：

```text
估算净利 = Amazon 售价
         - 采购成本（CNY / 汇率）
         - 单件头程
         - Amazon 佣金
         - FBA 配送费
         - 广告 / 退货 / 仓储 / 汇损 / 税费准备金
```

雷达脚本只自动计入售价、采购、头程配置、佣金配置和 FBA；其余项必须在打样和试销阶段继续扣减。不得把未计入项说成“净赚”。

## 6. 安全门槛

雷达只做研究与筛选，不执行自动下单、付款、询盘或供应商消息发送。所有采购动作必须由 Cissy 人工确认。
