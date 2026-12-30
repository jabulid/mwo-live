#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CLI entry: python -m mwo_live [--port N] [--state DIR] [--check]."""
from __future__ import annotations

import argparse
import json

from . import collector, core, server


def main() -> int:
    parser = argparse.ArgumentParser(prog="mwo_live", description="Local read-only live board for mwo")
    parser.add_argument("--config", help="path to config.json")
    parser.add_argument("--port", type=int, help="override bind port (loopback only)")
    parser.add_argument("--state", help="override MWO_STATE directory")
    parser.add_argument("--check", action="store_true", help="print current state as JSON and exit")
    args = parser.parse_args()

    config = core.load_config(args.config)
    if args.port is not None:
        config["port"] = args.port
    if args.state:
        import os
        os.environ["MWO_STATE"] = args.state

    if args.check:
        print(json.dumps(collector.collect_state(config), ensure_ascii=False, indent=2))
        return 0

    try:
        server.serve(config)
    except OSError:
        # Another board instance already owns this port; exit quietly.
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
