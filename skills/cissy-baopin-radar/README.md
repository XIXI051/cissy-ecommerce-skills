# 跨境爆品雷达 v4.3.0

Sorftime MCP 驱动的 Amazon 市场发现 + 1688 找货 + 证据台账 + 供应商规格门 + Go/No-Go 决策。

## 快速运行

```bash
python3.12 baopin_radar.py --keywords-file keywords.csv --keyword 瑜伽垫 --data-source mcp --mcp-pages 3 --patent-top 5 --output-dir output/smoke
```

完整说明见 `SKILL.md`，供应链字段和风险 SOP 见 `docs/1688-supply-chain.md`。

v4.3 修复按关键词证据门、partial 分页数据保留、行动单规格状态和自动规格全样本统计；继续保留利润绑定、三档利润和官方入口提示。

## 环境要求

- Python 3.9+
- `SORFTIME_MCP_KEY` 已配置
- 可访问 `https://mcp.sorftime.com`
- 不依赖第三方 Python 包
