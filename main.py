"""Command-line runner for the NHSE aggregate capacity simulation."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Sequence

from nhse.monte_carlo import run_monte_carlo
from nhse.simulation import load_scenario, run_capacity_sensitivity, run_scenario

DEFAULT_CONFIG = Path(__file__).resolve().parent / "examples" / "scenario.json"



def _parse_capacity_multipliers(value: str) -> tuple[float, ...]:
    """Parse a comma-separated list of capacity multipliers."""
    try:
        return tuple(float(part.strip()) for part in value.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "capacity multipliers must be comma-separated numbers."
        ) from exc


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
        "--capacity-multipliers",
        type=_parse_capacity_multipliers,
        default=None,
        metavar="LIST",
        help="Run a capacity sensitivity analysis, e.g. 0.5,1,1.5,2.",
    )
    parser.add_argument(
        "--monte-carlo-replications",
        type=int,
        default=None,
        metavar="COUNT",
        help="Run 2 to 100 seeded Monte Carlo replications and summarize metric variability.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Write the JSON report to this path instead of standard output.",
    )
    return parser


def _write_report(output_path: Path, rendered: str) -> None:
    """Atomically write a report so an interrupted run cannot leave partial JSON."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=output_path.parent,
            prefix=f".{output_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary_path = Path(handle.name)
            handle.write(rendered)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, output_path)
    except Exception:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.output is not None and args.output.resolve() == args.config.resolve():
            raise ValueError("--output must not overwrite the input scenario file.")
        scenario = load_scenario(args.config)
        if args.seed is not None:
            if args.seed < 0 or args.seed > (2**63) - 1:
                raise ValueError("--seed must be between 0 and 9223372036854775807.")
            scenario = replace(scenario, seed=args.seed)
        if args.capacity_multipliers is not None and args.monte_carlo_replications is not None:
            raise ValueError("--capacity-multipliers and --monte-carlo-replications are separate analysis modes and cannot be combined.")
        if args.monte_carlo_replications is not None:
            report = run_monte_carlo(scenario, args.monte_carlo_replications)
        elif args.capacity_multipliers is not None:
            report = run_capacity_sensitivity(scenario, args.capacity_multipliers)
        else:
            report = run_scenario(scenario)
        rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
        if args.output is None:
            sys.stdout.write(rendered)
        else:
            _write_report(args.output, rendered)
            sys.stdout.write(f"Results written to {args.output}\n")
    except (OSError, ValueError, RuntimeError) as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
