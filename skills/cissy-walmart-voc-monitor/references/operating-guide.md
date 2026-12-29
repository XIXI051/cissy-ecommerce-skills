# walmart-voc-monitor Operating Guide

- Input: ad_handoff.json、ProductId/watchlist
- Output: voc_handoff.json、watchlist_report.json、voc_themes.json
- Tag URL: https://open.sorftime.com/
- Read upstream handoff before data calls.
- Stop on BLOCKED, quota, auth, or invalid evidence.