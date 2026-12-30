# Cissy E-commerce Skills

面向跨境电商卖家的一套 AI Agent 技能（Skills），覆盖 Amazon、Walmart、全球消费者偏好分析与爆品雷达的
选品、市场分析、关键词、Listing、图片、广告、利润测算、供应链、VOC 监控与专利风险筛查。

共 32 个 Skill。每个 Skill 位于 `skills/<slug>/SKILL.md`，可被支持 `SKILL.md` 规范的 Agent 加载。

## 安装

仓库地址：https://github.com/XIXI051/cissy-ecommerce-skills

通过 skills.sh 安装：

```bash
npx skills add XIXI051/cissy-ecommerce-skills
```

部分 Skill 依赖 Sorftime MCP 数据服务；使用前请在官方入口 `https://open.sorftime.com/` 配置访问凭证（Account-SK），
不要在对话、日志或笔记中回显完整 Key。

## Amazon 系列（19）

| Slug | 名称 | 版本 | 摘要 |
|---|---|---|---|
| `cissy-amz-ad-planning` | Cissy·Amazon 广告规划 | 1.0.0 | 基于关键词数据规划 SP/SB/SD 广告结构、预算、出价、否定词、Search Term 优化与广告报告分析。 |
| `cissy-amz-competitor-monitor` | Cissy·Amazon 竞品监控 | 1.0.0 | 监控 Amazon 竞品价格、BSR、库存、Buy Box、跟卖、关键词排名、流量结构与店铺健康度。 |
| `cissy-amz-cpc-keywords` | Cissy·Amazon CPC 关键词 | 1.0.0 | 构建 Amazon 核心词、长尾词、场景词、痛点词库，并分析搜索量、CPC、竞争度与流量词反查。 |
| `cissy-amz-fullchain-jtbd` | Cissy·Amazon 全链路 JTBD 编排 | 1.0.0 | 按 JTBD 与行为信号编排 Amazon 选品、验证、供应链、利润、关键词、Listing、图片、广告、VOC 与监控的全链路决策。 |
| `cissy-amz-image-creator` | Cissy·Amazon 数据驱动图片 | 1.0.1 | 结合 VOC、关键词、场景与用户痛点生成 Amazon 主图、A+ 图片和社媒图提示词。 |
| `cissy-amz-listing-creator` | Cissy·Amazon Listing 创作 | 1.0.0 | 生成和优化 Amazon 标题、五点、描述、后台关键词，并进行合规、关键词覆盖与 Listing 评分诊断。 |
| `cissy-amz-market-analysis` | Cissy·Amazon 市场分析 | 1.0.0 | 分析 Amazon 类目容量、竞争格局、价格带、品牌集中度、变体缺口与进入策略。 |
| `cissy-amz-offplatform-demand-radar` | Cissy·站外需求雷达 | 1.0.0 | 从 Reddit、论坛、YouTube、TikTok、Instagram 等站外渠道发现需求、验证虚假需求并形成观察清单。 |
| `cissy-amz-profit-calc` | Cissy·Amazon 利润测算 | 1.0.0 | 测算 Amazon FBA 费用、佣金、毛利净利、盈亏平衡销量、定价与隐赚指数。 |
| `cissy-amz-selection` | Cissy·Amazon 选品引擎 | 1.0.0 | 基于 HPI、替换机会、新品爆发、季节景气与动作机会图谱发现 Amazon 蓝海和爆款候选。 |
| `cissy-amz-supply-chain` | Cissy·1688 供应链找货 | 1.0.0 | 支持 1688 找工厂、找货源、图片搜品、供应商对比、跨平台价差与采购利润评估。 |
| `cissy-amz-voc-analysis` | Cissy·Amazon VOC 客户声音 | 1.0.0 | 批量分析 Amazon 评论、Q&A、差评痛点、好评卖点、使用场景与社媒需求，反哺 Listing 和产品改进。 |
| `cissy-ecommerce-visual-copywriting` | Cissy·电商视觉文案策划 | 1.0.1 | 将商品资料、目标人群和平台规则转成主图、详情页、Listing、A+ Storyboard、图内文案与生图 Prompt。 |
| `cissy-product-shots-detail-page` | Cissy·Amazon A+ 详情页 | 1.0.2 | 设计 Amazon A+ 详情页模块、安全区、文案层级、尺寸规范与跨模块视觉一致性。 |
| `cissy-product-shots-image-gen` | Cissy·商品图生成引擎 | 1.0.2 | 统一调度 OpenAI、Gemini 等图像模型，支持文生图、图生图、参考图缩放与批量生成。 |
| `cissy-product-shots-main-image` | Cissy·Amazon 主图与副图 | 1.0.2 | 生成符合 Amazon 规则的主图及信息图、多角度、细节、场景、变体、尺寸等副图方案。 |
| `cissy-sorftime-data-cli` | Cissy·Sorftime 多平台数据 CLI | 1.7.0 | Sorftime 多平台商品数据 CLI/API/MCP 助手，覆盖 Amazon、Shopee、Walmart、1688、Temu、TikTok 等平台的数据查询、关键词、评论、广告与监控。 |
| `cissy-sorftime-patent-risk` | Cissy·Sorftime 专利风险筛查 | 1.0.0 | 在选品、上架和改款前进行外观设计专利与关键词专利初筛，输出风险分级、证据和下一步建议。 |
| `cissy-sorftime-seller-agent` | Cissy·Sorftime 卖家助手 | 3.6.3 | 面向跨境卖家的 Sorftime 数据分析与选品智能体，覆盖选品、竞品、关键词、利润、ASIN 拆解、市场情报与社媒舆情。 |

## Walmart 系列（11）

| Slug | 名称 | 版本 | 摘要 |
|---|---|---|---|
| `cissy-walmart-ad-planning` | Cissy·Walmart 广告规划 | 1.1.2 | 沃尔玛投放优先级、活动结构、预算带与否定策略；没有 CPC 时不虚构出价。 |
| `cissy-walmart-fullchain` | Cissy·Walmart 全链路编排 | 1.1.2 | Walmart 全链路模块路由与流程编排，串联选品、Listing、图片、广告、利润与监控。 |
| `cissy-walmart-image-creator` | Cissy·Walmart 图片与视觉脚本 | 1.1.2 | 沃尔玛主图、场景图、信息图、包装图与 Rich Media 视觉脚本生成。 |
| `cissy-walmart-keywords` | Cissy·Walmart 关键词词库 | 1.1.2 | 沃尔玛关键词研究、反查、四类词库、场景/痛点语言与 Listing 映射。 |
| `cissy-walmart-listing-creator` | Cissy·Walmart Listing 创作 | 1.1.2 | 沃尔玛 Listing 标题、Key Features、描述、属性与 Rich Media 文案。 |
| `cissy-walmart-market-analysis` | Cissy·Walmart 市场分析 | 1.1.2 | 沃尔玛类目容量、价格带、品牌集中度、1P/WFS、评论门槛与竞品格局分析。 |
| `cissy-walmart-patent-risk` | Cissy·Walmart 专利风险筛查 | 1.1.2 | 沃尔玛产品外观图搜、关键词专利初筛、合规分类、风险闸门与改款建议。 |
| `cissy-walmart-profit-calc` | Cissy·Walmart 利润测算 | 1.1.2 | 沃尔玛 WFS、Referral、采购、头程、退货与仓储利润测算。 |
| `cissy-walmart-selection` | Cissy·Walmart 动作拆解选品 | 1.1.2 | 沃尔玛美国站动作拆解选品：用户任务、场景、约束、动作链、friction 与 Go/No-Go。 |
| `cissy-walmart-supply-chain` | Cissy·Walmart 供应链找货 | 1.1.2 | 沃尔玛产品 1688/工厂找货、MOQ、FOB、包装尺寸、头程与供应商可复现性分析。 |
| `cissy-walmart-voc-monitor` | Cissy·Walmart VOC 监控 | 1.1.2 | 沃尔玛评论/VOC、社媒 VOC、价格/库存/卖家/履约变化监控与反馈回流。 |

## 全球市场偏好分析（1）

| Slug | 名称 | 版本 | 摘要 |
|---|---|---|---|
| `cissy-global-consumer-preference-analysis` | Cissy·全球消费者偏好分析 | 1.0.0 | 用 Sorftime MCP 做单品全球消费者偏好分析：覆盖亚马逊八站与 Shopee 三国，定位类目竞品、抽取属性/价格段/场景/新兴特征，输出分站点开品建议与跨站新品布局报告。 |

## 爆品雷达（1）

| Slug | 名称 | 版本 | 摘要 |
|---|---|---|---|
| `cissy-baopin-radar` | Cissy·跨境爆品雷达 | 4.3.0 | 基于 Sorftime MCP 的跨境爆品选品闭环：Amazon 市场发现、1688 找货、按词证据门、规格与供应商合格门、三档利润、专利门与 Go/No-Go 决策。 |

## 目录结构

```
cissy-ecommerce-skills/
├── README.md
├── skills-index.json
└── skills/
    ├── <skill-slug>/
    │   ├── SKILL.md
    │   ├── references/
    │   ├── scripts/
    │   └── NOTICES/LICENSE.txt
    └── ...
```
