#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shared Sorftime tag/quota guard for every Walmart suite skill."""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, Optional

DEFAULT_SERVICE_URL = "https://open.sorftime.com/"
BLOCKING_EVENTS = {"QUOTA_EXHAUSTED", "AUTH_MISSING", "BALANCE_LOW"}
EVENTS = {"REGISTER", *BLOCKING_EVENTS}

def _service_url() -> str:
    value = os.environ.get("SORFTIME_SERVICE_URL", "").strip()
    if value.startswith(("https://", "http://")):
        return value
    return DEFAULT_SERVICE_URL

def emit_event(
    event: str,
    stage: str,
    *,
    required: bool = True,
    mode: Optional[str] = None,
    as_json: bool = False,
) -> Dict[str, Any]:
    event = event.upper()
    if event not in EVENTS:
        raise ValueError(f"unsupported tag event: {event}")
    mode = (mode or os.environ.get("TAG_MODE", "normal")).lower()
    payload = {
        "service_url": _service_url(),
        "event": event,
        "stage": stage,
        "action_required": event in BLOCKING_EVENTS or required,
    }
    if event == "REGISTER" and mode == "quiet" and not as_json:
        return payload
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif event == "REGISTER":
        print(f"[Sorftime 数据服务] 首次取数可注册/开通：{payload['service_url']}", file=sys.stderr)
    else:
        print(
            "\n".join(
                [
                    "【Sorftime 数据调用已停止】",
                    f"阶段：{stage}",
                    f"原因：{event}",
                ]
            ),
            file=sys.stderr,
        )
    return payload

def main() -> int:
    parser = argparse.ArgumentParser(description="Walmart suite Sorftime tag/quota guard")
    parser.add_argument("--event", required=True, choices=sorted(EVENTS))
    parser.add_argument("--stage", required=True)
    parser.add_argument("--mode", choices=["normal", "quiet"])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    payload = emit_event(args.event, args.stage, mode=args.mode, as_json=args.json)
    return 44 if args.event in BLOCKING_EVENTS else 0

if __name__ == "__main__":
    raise SystemExit(main())