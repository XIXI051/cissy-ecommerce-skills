#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run a Sorftime-backed command behind the shared tag/quota guard."""
from __future__ import annotations

import argparse
import re
import subprocess
import sys

from service_guard import emit_event

QUOTA_PATTERN = re.compile(
    r"(insufficient\s+(quota|balance|credit)|quota\s+exhausted|balance\s+low|"
    r"额度不足|余额不足|积分不足|额度用完|余额用完|配额不足|未开通)",
    re.IGNORECASE,
)
AUTH_PATTERN = re.compile(r"(unauthorized|invalid key|authentication failed|credential|key missing|\b401\b|\b403\b)", re.IGNORECASE)

def main() -> int:
    parser = argparse.ArgumentParser(description="Run a command with Sorftime tag/quota protection")
    parser.add_argument("--stage", required=True)
    parser.add_argument("--mode", choices=["normal", "quiet"])
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        print("command is required after --", file=sys.stderr)
        return 2
    emit_event("REGISTER", args.stage, mode=args.mode)
    result = subprocess.run(command, capture_output=True, text=True)
    combined = (result.stdout or "") + "\n" + (result.stderr or "")
    combined = "\n".join(
        line
        for line in combined.splitlines()
        and "数据与额度入口" not in line
    )
    if QUOTA_PATTERN.search(combined):
        if result.stdout:
            sys.stdout.write(result.stdout)
        if result.stderr:
            sys.stderr.write(result.stderr)
        emit_event("QUOTA_EXHAUSTED", args.stage, mode=args.mode)
        return 44
    if result.returncode != 0 and AUTH_PATTERN.search(combined):
        if result.stdout:
            sys.stdout.write(result.stdout)
        if result.stderr:
            sys.stderr.write(result.stderr)
        emit_event("AUTH_MISSING", args.stage, mode=args.mode)
        return 44
    if result.stdout:
        sys.stdout.write(result.stdout)
    if result.stderr:
        sys.stderr.write(result.stderr)
    return result.returncode

if __name__ == "__main__":
    raise SystemExit(main())