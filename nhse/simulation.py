"""Synthetic discrete-event simulation for aggregate health-facility planning.

This module is for operational education and scenario exploration. It is not
clinical decision support and does not model individual patient care.
"""
from __future__ import annotations

import heapq
import json
import math
import random
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

MAX_FACILITIES = 100
MAX_EXPECTED_ARRIVALS = 100_000
MAX_SIMULATED_ARRIVALS = 250_000
MAX_SIMULATION_HOURS = 8_760.0
MAX_CAPACITY = 10_000
MAX_SCENARIO_FILE_BYTES = 1_048_576


@dataclass(frozen=True, slots=True)
class FacilityConfig:
    """Aggregate arrival and service-capacity settings for one facility."""
    name: str
    arrival_rate_per_hour: float
    service_time_minutes: float
    capacity: int


@dataclass(frozen=True, slots=True)
class ScenarioConfig:
    """A reproducible scenario with independent facilities."""
    simulation_hours: float
    seed: int
    facilities: tuple[FacilityConfig, ...]


def _number(value: Any, field: str, minimum: float, maximum: float,
            minimum_open: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"'{field}' must be a number.")
    try:
        result = float(value)
    except (OverflowError, ValueError) as exc:
        raise ValueError(f"'{field}' must be finite.") from exc
    if not math.isfinite(result):
        raise ValueError(f"'{field}' must be finite.")
    invalid_min = result <= minimum if minimum_open else result < minimum
    if invalid_min or result > maximum:
        rule = "greater than" if minimum_open else "at least"
        raise ValueError(f"'{field}' must be {rule} {minimum:g} and at most {maximum:g}.")
    return result


def _integer(value: Any, field: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"'{field}' must be an integer.")
    if value < minimum or value > maximum:
        raise ValueError(f"'{field}' must be between {minimum} and {maximum}.")
    return value


def _object(value: Any, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{field} must be a JSON object.")
    return value


def _keys(value: dict[str, Any], required: set[str], field: str) -> None:
    missing = required - value.keys()
    extra = value.keys() - required
    if missing:
        raise ValueError(f"{field} is missing required field(s): {', '.join(sorted(missing))}.")
    if extra:
        raise ValueError(f"{field} contains unknown field(s): {', '.join(sorted(extra))}.")


def parse_scenario(raw: Any) -> ScenarioConfig:
    """Validate and freeze a decoded JSON scenario."""
    data = _object(raw, "Scenario")
    _keys(data, {"simulation_hours", "seed", "facilities"}, "Scenario")
    hours = _number(data["simulation_hours"], "simulation_hours", 0.0,
                    MAX_SIMULATION_HOURS, minimum_open=True)
    seed = _integer(data["seed"], "seed", 0, 2**63 - 1)
    raw_facilities = data["facilities"]
    if not isinstance(raw_facilities, list) or not raw_facilities:
        raise ValueError("'facilities' must be a non-empty array.")
    if len(raw_facilities) > MAX_FACILITIES:
        raise ValueError(f"'facilities' cannot contain more than {MAX_FACILITIES} entries.")

    facilities: list[FacilityConfig] = []
    names: set[str] = set()
    expected = 0.0
    fields = {"name", "arrival_rate_per_hour", "service_time_minutes", "capacity"}
    for index, item in enumerate(raw_facilities):
        context = f"facilities[{index}]"
        row = _object(item, context)
        _keys(row, fields, context)
        name = row["name"]
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80:
            raise ValueError(f"{context}.name must be a non-empty string of at most 80 characters.")
        name = name.strip()
        if name.casefold() in names:
            raise ValueError(f"Facility names must be unique; duplicate name: '{name}'.")
        names.add(name.casefold())
        rate = _number(row["arrival_rate_per_hour"], f"{context}.arrival_rate_per_hour",
                       0.0, 1_000_000.0)
        service = _number(row["service_time_minutes"], f"{context}.service_time_minutes",
                          0.0, 10_080.0, minimum_open=True)
        capacity = _integer(row["capacity"], f"{context}.capacity", 1, MAX_CAPACITY)
        expected += rate * hours
        facilities.append(FacilityConfig(name, rate, service, capacity))
    if expected > MAX_EXPECTED_ARRIVALS:
        raise ValueError(
            "The combined expected demand exceeds the safety limit of "
            f"{MAX_EXPECTED_ARRIVALS:,} arrivals per scenario. Reduce the rate or duration."
        )
    return ScenarioConfig(hours, seed, tuple(facilities))


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Build a JSON object while rejecting duplicate keys at every nesting level."""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON object key: '{key}'.")
        result[key] = value
    return result


def load_scenario(path: str | Path) -> ScenarioConfig:
    """Load a bounded UTF-8 JSON scenario from disk and validate it."""
    scenario_path = Path(path)
    try:
        with scenario_path.open("rb") as handle:
            raw_bytes = handle.read(MAX_SCENARIO_FILE_BYTES + 1)
        if len(raw_bytes) > MAX_SCENARIO_FILE_BYTES:
            raise ValueError(
                f"Scenario file exceeds the {MAX_SCENARIO_FILE_BYTES:,}-byte size limit."
            )
        raw_text = raw_bytes.decode("utf-8")
        raw = json.loads(raw_text, object_pairs_hook=_unique_json_object)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Invalid JSON in '{scenario_path}' at line {exc.lineno}, "
            f"column {exc.colno}: {exc.msg}"
        ) from exc
    except UnicodeDecodeError as exc:
        raise ValueError(f"Scenario file '{scenario_path}' is not valid UTF-8.") from exc
    return parse_scenario(raw)


def simulate_facility(config: FacilityConfig, simulation_hours: float,
                      seed: int) -> dict[str, Any]:
    """Run a FIFO multi-server queue; drain all arrivals after the arrival window."""
    if not isinstance(config, FacilityConfig):
        raise ValueError("config must be a FacilityConfig instance.")
    if not isinstance(config.name, str) or not config.name.strip() or len(config.name.strip()) > 80:
        raise ValueError("Facility name must contain 1 to 80 non-whitespace characters.")
    hours = _number(simulation_hours, "simulation_hours", 0.0,
                    MAX_SIMULATION_HOURS, minimum_open=True)
    seed = _integer(seed, "seed", 0, 2**63 - 1)
    facility = FacilityConfig(
        config.name.strip(),
        _number(config.arrival_rate_per_hour, "arrival_rate_per_hour", 0.0, 1_000_000.0),
        _number(config.service_time_minutes, "service_time_minutes", 0.0,
                10_080.0, minimum_open=True),
        _integer(config.capacity, "capacity", 1, MAX_CAPACITY),
    )
    if facility.arrival_rate_per_hour * hours > MAX_EXPECTED_ARRIVALS:
        raise ValueError("Expected facility arrivals exceed the safety limit of 100,000.")

    horizon = hours * 60.0
    # Keep arrival and service streams independent. This makes arrivals identical
    # when capacity changes, which is important for fair sensitivity comparisons.
    arrival_rng = random.Random(seed)
    service_rng = random.Random(seed ^ 0x9E3779B97F4A7C15)
    rate = facility.arrival_rate_per_hour / 60.0
    queue: deque[float] = deque()
    waits: list[float] = []
    events: list[tuple[float, int, int]] = []
    sequence = active = arrivals = completed = max_queue = 0
    busy_minutes = latest_completion = 0.0

    def start_service(start: float) -> None:
        nonlocal sequence, active, busy_minutes
        duration = service_rng.expovariate(1.0 / facility.service_time_minutes)
        finish = start + duration
        busy_minutes += max(0.0, min(finish, horizon) - min(start, horizon))
        sequence += 1
        heapq.heappush(events, (finish, 0, sequence))
        active += 1

    if rate > 0:
        first = arrival_rng.expovariate(rate)
        if first <= horizon:
            sequence += 1
            heapq.heappush(events, (first, 1, sequence))

    while events:
        event_time, event_type, _ = heapq.heappop(events)
        if event_type == 1:
            arrivals += 1
            if arrivals > MAX_SIMULATED_ARRIVALS:
                raise ValueError(
                    f"'{facility.name}' exceeded the runtime safety limit of "
                    f"{MAX_SIMULATED_ARRIVALS:,} arrivals. Reduce demand or duration."
                )
            if active < facility.capacity:
                waits.append(0.0)
                start_service(event_time)
            else:
                queue.append(event_time)
                max_queue = max(max_queue, len(queue))
            next_arrival = event_time + arrival_rng.expovariate(rate)
            if next_arrival <= horizon:
                sequence += 1
                heapq.heappush(events, (next_arrival, 1, sequence))
        else:
            completed += 1
            active -= 1
            latest_completion = event_time
            if queue:
                queued_at = queue.popleft()
                wait = max(0.0, event_time - queued_at)
                waits.append(wait)
                start_service(event_time)

    if completed != arrivals or len(waits) != arrivals:
        raise RuntimeError("Simulation ended before every arrival completed service.")
    waits.sort()
    total_wait = math.fsum(waits)
    mean_wait = total_wait / arrivals if arrivals else 0.0
    p95_wait = waits[max(0, math.ceil(0.95 * arrivals) - 1)] if arrivals else 0.0
    waited = sum(wait > 0.0 for wait in waits)
    utilization = busy_minutes / (facility.capacity * horizon)
    return {
        "name": facility.name,
        "arrivals": arrivals,
        "completed": completed,
        "patients_waited": waited,
        "total_wait_minutes": round(total_wait, 6),
        "mean_wait_minutes": round(mean_wait, 4),
        "p95_wait_minutes": round(p95_wait, 4),
        "max_queue_length": max_queue,
        "busy_minutes_in_window": round(busy_minutes, 6),
        "capacity": facility.capacity,
        "capacity_utilization": round(min(1.0, utilization), 4),
        "throughput_per_hour": round(completed / hours, 4),
        "drain_time_minutes": round(max(0.0, latest_completion - horizon), 4),
    }


def run_scenario(scenario: ScenarioConfig) -> dict[str, Any]:
    """Simulate every facility and return a JSON-serializable report."""
    if not isinstance(scenario, ScenarioConfig):
        raise ValueError("scenario must be a ScenarioConfig instance.")
    scenario = parse_scenario({
        "simulation_hours": scenario.simulation_hours,
        "seed": scenario.seed,
        "facilities": [
            {
                "name": item.name,
                "arrival_rate_per_hour": item.arrival_rate_per_hour,
                "service_time_minutes": item.service_time_minutes,
                "capacity": item.capacity,
            }
            for item in scenario.facilities
        ],
    })
    seed_generator = random.Random(scenario.seed)
    facility_seeds = [seed_generator.getrandbits(63) for _ in scenario.facilities]
    results = [
        simulate_facility(item, scenario.simulation_hours, facility_seed)
        for item, facility_seed in zip(scenario.facilities, facility_seeds, strict=True)
    ]
    total_arrivals = sum(row["arrivals"] for row in results)
    total_completed = sum(row["completed"] for row in results)
    total_wait = math.fsum(row["total_wait_minutes"] for row in results)
    available_capacity = math.fsum(
        item.capacity * scenario.simulation_hours for item in scenario.facilities
    )
    busy_capacity_minutes = math.fsum(
        row["busy_minutes_in_window"] for row in results
    )
    available_capacity_minutes = math.fsum(
        item.capacity * scenario.simulation_hours * 60.0
        for item in scenario.facilities
    )
    summary = {
        "facility_count": len(results),
        "total_arrivals": total_arrivals,
        "total_completed": total_completed,
        "total_wait_minutes": round(total_wait, 6),
        "total_patients_waited": sum(row["patients_waited"] for row in results),
        "overall_mean_wait_minutes": round(total_wait / total_arrivals, 4)
        if total_arrivals else 0.0,
        "total_busy_minutes_in_window": round(busy_capacity_minutes, 6),
        "overall_capacity_utilization": round(
            busy_capacity_minutes / available_capacity_minutes, 4
        ) if available_capacity_minutes else 0.0,
        "maximum_queue_length": max((row["max_queue_length"] for row in results), default=0),
    }
    return {
        "model": "NHSE aggregate discrete-event model v2",
        "scenario": {
            "simulation_hours": scenario.simulation_hours,
            "seed": scenario.seed,
        },
        "summary": summary,
        "facilities": results,
    }


def run_capacity_sensitivity(
    scenario: ScenarioConfig, capacity_multipliers: Sequence[float]
) -> dict[str, Any]:
    """Compare capacity levels using identical random streams across runs.

    Every facility is scaled by the same multiplier and rounded upward to a whole
    service position. Arrival random streams remain independent of service starts,
    so every capacity level sees identical arrival events for a fixed scenario seed.
    """
    if not isinstance(scenario, ScenarioConfig):
        raise ValueError("scenario must be a ScenarioConfig instance.")
    validated = parse_scenario({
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
    if isinstance(capacity_multipliers, (str, bytes)) or not isinstance(
        capacity_multipliers, Sequence
    ):
        raise ValueError("capacity_multipliers must be a sequence of numeric values.")
    if len(capacity_multipliers) < 2 or len(capacity_multipliers) > 12:
        raise ValueError("Capacity sensitivity requires between 2 and 12 multipliers.")

    multipliers = tuple(
        _number(value, f"capacity_multipliers[{index}]", 0.0, 10.0, minimum_open=True)
        for index, value in enumerate(capacity_multipliers)
    )
    if any(current <= previous for previous, current in zip(multipliers, multipliers[1:])):
        raise ValueError("Capacity multipliers must be unique and strictly increasing.")

    capacity_levels: list[tuple[float, tuple[FacilityConfig, ...]]] = []
    for multiplier in multipliers:
        scaled_facilities = tuple(
            FacilityConfig(
                name=facility.name,
                arrival_rate_per_hour=facility.arrival_rate_per_hour,
                service_time_minutes=facility.service_time_minutes,
                capacity=max(1, math.ceil(facility.capacity * multiplier)),
            )
            for facility in validated.facilities
        )
        if any(facility.capacity > MAX_CAPACITY for facility in scaled_facilities):
            raise ValueError(
                f"Capacity multiplier {multiplier:g} produces a capacity above "
                f"the per-facility limit of {MAX_CAPACITY:,}."
            )
        capacity_levels.append((multiplier, scaled_facilities))

    levels: list[dict[str, Any]] = []
    for multiplier, scaled_facilities in capacity_levels:
        level_report = run_scenario(
            ScenarioConfig(validated.simulation_hours, validated.seed, scaled_facilities)
        )
        levels.append({
            "capacity_multiplier": multiplier,
            "summary": level_report["summary"],
            "facilities": level_report["facilities"],
        })

    return {
        "model": "NHSE aggregate discrete-event model v2",
        "analysis": {
            "type": "capacity_sensitivity",
            "randomness_method": "independent arrival and service streams with common seeds across capacity levels",
            "capacity_rounding": "each scaled facility capacity is rounded up to the next whole service position",
            "multipliers": list(multipliers),
        },
        "scenario": {
            "simulation_hours": validated.simulation_hours,
            "seed": validated.seed,
        },
        "results": levels,
    }
