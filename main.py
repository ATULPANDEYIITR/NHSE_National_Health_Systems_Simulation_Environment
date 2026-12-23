"""Command-line runner for the NHSE aggregate capacity simulation."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Sequence

from nhse.simulation import load_scenario, run_scenario

DEFAULT_CONFIG = Path(__file__).resolve().parent / "examples" / "scenario.json"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run an aggregate health-facility demand and capacity simulation."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG,
        help=f"JSON scenario file (default: {DEFAULT_CONFIG.name} in examples/).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Override the scenario seed for a reproducible run.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Write the JSON report to this path instead of standard output.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        scenario = load_scenario(args.config)
        if args.seed is not None:
            if args.seed < 0 or args.seed > (2**63) - 1:
                raise ValueError("--seed must be between 0 and 9223372036854775807.")
            scenario = replace(scenario, seed=args.seed)
        report = run_scenario(scenario)
        rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
        if args.output is None:
            sys.stdout.write(rendered)
        else:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered, encoding="utf-8")
            sys.stdout.write(f"Results written to {args.output}\n")
    except (OSError, ValueError, RuntimeError) as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
