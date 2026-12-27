"""Monte Carlo replication analysis for aggregate NHSE scenarios.

The reported spread describes variability under the configured synthetic model.
It is not a confidence interval, calibrated forecast, or clinical indicator.
"""
from __future__ import annotations

import math
import statistics
from typing import Any

from nhse.simulation import ScenarioConfig, parse_scenario, run_scenario

MAX_REPLICATIONS = 100
MAX_TOTAL_EXPECTED_ARRIVALS = 1_000_000
MAX_SEED_EXCLUSIVE = 2**63

SUMMARY_METRICS = (
    "total_arrivals",
    "total_completed",
    "total_patients_waited",
    "overall_mean_wait_minutes",
    "total_wait_minutes",
    "overall_capacity_utilization",
    "total_busy_minutes_in_window",
    "maximum_queue_length",
)


def _validated_scenario(scenario: ScenarioConfig) -> ScenarioConfig:
    """Re-validate a scenario object before starting repeated simulations."""
    if not isinstance(scenario, ScenarioConfig):
        raise ValueError("scenario must be a ScenarioConfig instance.")
    return parse_scenario({
        "simulation_hours": scenario.simulation_hours,
        "seed": scenario.seed,
        "facilities": [
            {
                "name": facility.name,
                "arrival_rate_per_hour": facility.arrival_rate_per_hour,
                "service_time_minutes": facility.service_time_minutes,
                "capacity": facility.capacity,
            }
            for facility in scenario.facilities
        ],
    })


def _nearest_rank(values: list[float | int], percentile: float) -> float | int:
    """Return a percentile using the nearest-rank definition."""
    ordered = sorted(values)
    rank = max(1, math.ceil(percentile * len(ordered)))
    return ordered[rank - 1]


def _distribution(values: list[float | int]) -> dict[str, float | int]:
    """Summarize a replication metric without implying inferential certainty."""
    return {
        "mean": round(math.fsum(values) / len(values), 6),
        "sample_std_dev": round(statistics.stdev(values), 6),
        "p05": _nearest_rank(values, 0.05),
        "median": statistics.median(values),
        "p95": _nearest_rank(values, 0.95),
        "minimum": min(values),
        "maximum": max(values),
    }


def run_monte_carlo(
    scenario: ScenarioConfig,
    replications: int = 30,
) -> dict[str, Any]:
    """Run seeded replications and summarize run-to-run metric variability.

    Replication seeds are consecutive values beginning at the scenario seed,
    wrapping within the simulator's supported non-negative 63-bit seed range.
    The total expected arrival count across the complete analysis is bounded.
    """
    validated = _validated_scenario(scenario)
    if isinstance(replications, bool) or not isinstance(replications, int):
        raise ValueError("replications must be an integer.")
    if replications < 2 or replications > MAX_REPLICATIONS:
        raise ValueError(
            f"replications must be between 2 and {MAX_REPLICATIONS}."
        )

    expected_per_run = math.fsum(
        facility.arrival_rate_per_hour * validated.simulation_hours
        for facility in validated.facilities
    )
    total_expected = expected_per_run * replications
    if total_expected > MAX_TOTAL_EXPECTED_ARRIVALS:
        raise ValueError(
            "Monte Carlo analysis exceeds the total expected-arrival safety "
            f"limit of {MAX_TOTAL_EXPECTED_ARRIVALS:,}. Reduce replications "
            "or scenario demand."
        )

    runs: list[dict[str, Any]] = []
    for index in range(replications):
        replication_seed = (validated.seed + index) % MAX_SEED_EXCLUSIVE
        report = run_scenario(
            ScenarioConfig(
                simulation_hours=validated.simulation_hours,
                seed=replication_seed,
                facilities=validated.facilities,
            )
        )
        runs.append({
            "replication": index + 1,
            "seed": replication_seed,
            "summary": report["summary"],
        })

    distributions = {
        metric: _distribution([run["summary"][metric] for run in runs])
        for metric in SUMMARY_METRICS
    }
    return {
        "model": "NHSE aggregate discrete-event model v2",
        "analysis": {
            "type": "monte_carlo",
            "replication_count": replications,
            "seed_schedule": (
                "consecutive seeds beginning at base_seed, wrapping modulo 2^63"
            ),
            "expected_arrival_budget": round(total_expected, 4),
            "expected_arrival_limit": MAX_TOTAL_EXPECTED_ARRIVALS,
            "statistic_method": (
                "arithmetic mean, sample standard deviation, median, and "
                "nearest-rank 5th and 95th percentiles"
            ),
            "interpretation": (
                "Empirical run-to-run variability under the configured model "
                "assumptions; not a confidence interval, calibrated forecast, "
                "or validated estimate of real-world health-system performance."
            ),
        },
        "scenario": {
            "simulation_hours": validated.simulation_hours,
            "base_seed": validated.seed,
        },
        "statistics": distributions,
        "runs": runs,
    }
