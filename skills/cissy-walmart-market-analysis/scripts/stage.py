#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sys
from pathlib import Path

suite_root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(suite_root / "walmart-fullchain" / "scripts"))
from stage_runtime import main as stage_main

if __name__ == "__main__":
    raise SystemExit(stage_main("walmart-market-analysis"))