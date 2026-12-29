# walmart-supply-chain Operating Guide

- Input: market_handoff.json、产品定义
- Output: supply_handoff.json、supplier_quote.json
- Tag URL: https://open.sorftime.com/
- Read upstream handoff before data calls.
- Stop on BLOCKED, quota, auth, or invalid evidence.