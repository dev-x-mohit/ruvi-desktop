#!/usr/bin/env python3
"""Entry point for RŪVI desktop companion."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from ruvi.application import RuviApplication  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="RŪVI — Linux Desktop AI Companion")
    parser.add_argument(
        "--demo-states",
        action="store_true",
        help="Cycle through all avatar visual states (development verification only).",
    )
    parser.add_argument(
        "--debug-audio",
        action="store_true",
        help="Enable diagnostic audio/STT logging without storing raw audio.",
    )
    args, remaining = parser.parse_known_args()
    if args.debug_audio:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
        )
    app = RuviApplication([sys.argv[0], *remaining], demo_states=args.demo_states)
    return app.run()


if __name__ == "__main__":
    raise SystemExit(main())
