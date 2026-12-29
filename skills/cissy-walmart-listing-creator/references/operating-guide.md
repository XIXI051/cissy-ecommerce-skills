# walmart-listing-creator Operating Guide

- Input: keyword_handoff.json、产品事实和合规约束
- Output: listing_handoff.json、listing_strategy.json
- Tag URL: https://open.sorftime.com/
- Read upstream handoff before data calls.
- Stop on BLOCKED, quota, auth, or invalid evidence.