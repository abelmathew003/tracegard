#!/usr/bin/env python3
"""Controlled Playwright Bot Simulation CLI Runner for TraceGuard.

Usage examples:
  python scripts/run_bot_simulation.py --type straight_line --count 1
  python scripts/run_bot_simulation.py --all --count 1
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from bot_simulator import DEFAULT_FRONTEND_URL, run_single_bot_session  # noqa: E402
from models import BotSimulationType  # noqa: E402


async def main_async(args: argparse.Namespace) -> None:
    types_to_run = (
        list(BotSimulationType)
        if args.all
        else [BotSimulationType(args.type)]
    )
    print(f"[TraceGuard Bot Runner] Target frontend: {args.frontend_url}")
    for sim_type in types_to_run:
        for idx in range(args.count):
            print(f" -> Running bot simulation '{sim_type.value}' ({idx + 1}/{args.count})...")
            res = await run_single_bot_session(
                simulation_type=sim_type,
                frontend_url=args.frontend_url,
            )
            print(
                f"    Completed: session_id={res['session_id']} | label=BOT | simulation_type={res['simulation_type']}"
            )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Execute controlled TraceGuard Playwright bot simulations."
    )
    parser.add_argument(
        "--type",
        choices=[t.value for t in BotSimulationType],
        default=BotSimulationType.STRAIGHT_LINE.value,
        help="Bot simulation category to run.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Run all 7 bot simulation categories sequentially.",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=1,
        help="Number of sessions per simulation category.",
    )
    parser.add_argument(
        "--frontend-url",
        default=DEFAULT_FRONTEND_URL,
        help="Live TraceGuard frontend URL.",
    )
    args = parser.parse_args()
    asyncio.run(main_async(args))


if __name__ == "__main__":
    main()
