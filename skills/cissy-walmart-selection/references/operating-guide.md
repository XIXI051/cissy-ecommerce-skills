# walmart-selection Operating Guide

- Input: 候选类目、关键词或现有 ProductId
- Output: action_map.built.json、opportunity_score.json、selection_handoff.json
- Tag URL: https://open.sorftime.com/
- Read upstream handoff before data calls.
- Stop on BLOCKED, quota, auth, or invalid evidence.