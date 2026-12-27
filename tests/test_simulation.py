"""Tests for the NHSE aggregate discrete-event simulator."""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from main import main
from nhse.monte_carlo import run_monte_carlo
from nhse.simulation import (
    FacilityConfig,
    load_scenario,
    parse_scenario,
    run_scenario,
    simulate_facility,
    run_capacity_sensitivity,
)

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "scenario.json"


class ScenarioTests(unittest.TestCase):
    def setUp(self) -> None:
        self.valid = {
            "simulation_hours": 8,
            "seed": 1234,
            "facilities": [{
                "name": "Test Facility",
                "arrival_rate_per_hour": 8,
                "service_time_minutes": 30,
                "capacity": 8,
            }],
        }

    def test_parses_valid_scenario(self) -> None:
        parsed = parse_scenario(self.valid)
        self.assertEqual(parsed.simulation_hours, 8.0)
        self.assertEqual(parsed.seed, 1234)
        self.assertEqual(parsed.facilities[0].name, "Test Facility")

    def test_rejects_missing_and_unknown_fields(self) -> None:
        with self.assertRaisesRegex(ValueError, "missing required field"):
            parse_scenario({"simulation_hours": 8, "seed": 1})
        with self.assertRaisesRegex(ValueError, "unknown field"):
            parse_scenario({**self.valid, "unexpected": True})

    def test_rejects_boolean_and_nonfinite_numbers(self) -> None:
        with self.assertRaisesRegex(ValueError, "must be a number"):
            parse_scenario({**self.valid, "simulation_hours": True})
        with self.assertRaisesRegex(ValueError, "must be finite"):
            parse_scenario({**self.valid, "simulation_hours": float("nan")})

    def test_rejects_duplicate_names_and_invalid_capacity(self) -> None:
        duplicate = {
            **self.valid,
            "facilities": self.valid["facilities"] + [
                {**self.valid["facilities"][0], "name": "test facility"}
            ],
        }
        with self.assertRaisesRegex(ValueError, "must be unique"):
            parse_scenario(duplicate)
        invalid = {
            **self.valid,
            "facilities": [{**self.valid["facilities"][0], "capacity": 0}],
        }
        with self.assertRaisesRegex(ValueError, "between 1 and"):
            parse_scenario(invalid)

    def test_rejects_excessive_expected_demand(self) -> None:
        invalid = {
            **self.valid,
            "simulation_hours": 8760,
            "facilities": [{
                **self.valid["facilities"][0],
                "arrival_rate_per_hour": 100,
            }],
        }
        with self.assertRaisesRegex(ValueError, "safety limit"):
            parse_scenario(invalid)

    def test_maximum_seed_supports_multiple_facilities(self) -> None:
        scenario = {
            **self.valid,
            "seed": (2**63) - 1,
            "facilities": self.valid["facilities"] * 2,
        }
        scenario["facilities"][1] = {
            **scenario["facilities"][1],
            "name": "Second Facility",
        }
        report = run_scenario(parse_scenario(scenario))
        self.assertEqual(report["summary"]["facility_count"], 2)
        self.assertEqual(report["summary"]["total_arrivals"], report["summary"]["total_completed"])

    def test_load_rejects_duplicate_json_keys(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "duplicate.json"
            path.write_text(
                '{"simulation_hours":8,"seed":1,"seed":2,"facilities":[]}',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "Duplicate JSON object key"):
                load_scenario(path)

    def test_load_rejects_oversized_scenario_file(self) -> None:
        from nhse.simulation import MAX_SCENARIO_FILE_BYTES

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "oversized.json"
            path.write_bytes(b" " * (MAX_SCENARIO_FILE_BYTES + 1))
            with self.assertRaisesRegex(ValueError, "size limit"):
                load_scenario(path)

    def test_rejects_huge_integer_without_overflow_leak(self) -> None:
        with self.assertRaisesRegex(ValueError, "must be finite"):
            parse_scenario({**self.valid, "simulation_hours": 10**10000})

    def test_loads_example_and_rejects_bad_json(self) -> None:
        self.assertEqual(len(load_scenario(EXAMPLE).facilities), 3)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            path.write_text("{not-json", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Invalid JSON"):
                load_scenario(path)


class SimulationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.valid = {
            "simulation_hours": 8,
            "seed": 1234,
            "facilities": [{
                "name": "Test Facility",
                "arrival_rate_per_hour": 8,
                "service_time_minutes": 30,
                "capacity": 8,
            }],
        }

    def test_seed_reproduces_facility_result(self) -> None:
        facility = FacilityConfig("Repeatable", 10, 35, 6)
        self.assertEqual(
            simulate_facility(facility, 24, 77),
            simulate_facility(facility, 24, 77),
        )

    def test_zero_arrivals_have_zero_metrics(self) -> None:
        result = simulate_facility(FacilityConfig("Quiet", 0, 45, 3), 24, 12)
        self.assertEqual(result["arrivals"], 0)
        self.assertEqual(result["completed"], 0)
        self.assertEqual(result["capacity_utilization"], 0.0)
        self.assertEqual(result["mean_wait_minutes"], 0.0)

    def test_capacity_prevents_queueing(self) -> None:
        result = simulate_facility(FacilityConfig("Large", 2, 30, 1000), 8, 123)
        self.assertGreater(result["arrivals"], 0)
        self.assertEqual(result["patients_waited"], 0)
        self.assertEqual(result["max_queue_length"], 0)

    def test_overload_queues_then_drains_every_arrival(self) -> None:
        result = simulate_facility(FacilityConfig("Busy", 60, 60, 1), 8, 123)
        self.assertGreater(result["patients_waited"], 0)
        self.assertGreater(result["max_queue_length"], 0)
        self.assertEqual(result["arrivals"], result["completed"])
        self.assertGreaterEqual(result["drain_time_minutes"], 0.0)
        self.assertLessEqual(result["capacity_utilization"], 1.0)

    def test_report_totals_match_facility_rows(self) -> None:
        report = run_scenario(load_scenario(EXAMPLE))
        self.assertEqual(report["summary"]["facility_count"], 3)
        self.assertEqual(
            report["summary"]["total_arrivals"],
            sum(item["arrivals"] for item in report["facilities"]),
        )
        self.assertEqual(
            report["summary"]["total_completed"],
            report["summary"]["total_arrivals"],
        )


    def test_capacity_changes_do_not_change_arrival_events(self) -> None:
        low = simulate_facility(FacilityConfig("Stable", 18, 42, 1), 24, 987)
        high = simulate_facility(FacilityConfig("Stable", 18, 42, 20), 24, 987)
        self.assertEqual(low["arrivals"], high["arrivals"])

    def test_capacity_sensitivity_preserves_arrivals_and_scales_capacity(self) -> None:
        scenario = parse_scenario(self.valid)
        report = run_capacity_sensitivity(scenario, (0.5, 1.0, 1.5))
        self.assertEqual(report["analysis"]["type"], "capacity_sensitivity")
        self.assertEqual(len(report["results"]), 3)
        arrivals_by_level = [
            [facility["arrivals"] for facility in level["facilities"]]
            for level in report["results"]
        ]
        self.assertEqual(arrivals_by_level[0], arrivals_by_level[1])
        self.assertEqual(arrivals_by_level[1], arrivals_by_level[2])
        self.assertEqual(
            [facility["capacity"] for facility in report["results"][0]["facilities"]],
            [4],
        )
        self.assertEqual(
            [facility["capacity"] for facility in report["results"][2]["facilities"]],
            [12],
        )

    def test_capacity_sensitivity_rejects_unsorted_and_excessive_levels(self) -> None:
        scenario = parse_scenario(self.valid)
        with self.assertRaisesRegex(ValueError, "strictly increasing"):
            run_capacity_sensitivity(scenario, (1.0, 0.5))
        with self.assertRaisesRegex(ValueError, "between 2 and 12"):
            run_capacity_sensitivity(scenario, (1.0,))

    def test_capacity_sensitivity_rejects_capacity_overflow(self) -> None:
        scenario = parse_scenario({
            **self.valid,
            "facilities": [{
                **self.valid["facilities"][0],
                "capacity": 10_000,
            }],
        })
        with self.assertRaisesRegex(ValueError, "above the per-facility limit"):
            run_capacity_sensitivity(scenario, (1.0, 1.1))

    def test_total_wait_summary_uses_facility_totals(self) -> None:
        report = run_scenario(load_scenario(EXAMPLE))
        facility_total = sum(
            item["total_wait_minutes"] for item in report["facilities"]
        )
        self.assertEqual(
            report["summary"]["total_wait_minutes"],
            round(facility_total, 6),
        )
        total_arrivals = report["summary"]["total_arrivals"]
        expected_mean = round(facility_total / total_arrivals, 4) if total_arrivals else 0.0
        self.assertEqual(report["summary"]["overall_mean_wait_minutes"], expected_mean)

    def test_busy_minutes_drive_exact_overall_utilization(self) -> None:
        report = run_scenario(load_scenario(EXAMPLE))
        total_busy = sum(
            row["busy_minutes_in_window"] for row in report["facilities"]
        )
        total_capacity_minutes = sum(
            row["capacity"] * report["scenario"]["simulation_hours"] * 60
            for row in report["facilities"]
        )
        self.assertAlmostEqual(
            report["summary"]["overall_capacity_utilization"],
            round(total_busy / total_capacity_minutes, 4),
        )
        self.assertEqual(
            report["summary"]["total_busy_minutes_in_window"],
            round(total_busy, 6),
        )

class MonteCarloTests(unittest.TestCase):
    def setUp(self) -> None:
        self.scenario = parse_scenario({
            "simulation_hours": 4,
            "seed": 1234,
            "facilities": [{
                "name": "Replication Facility",
                "arrival_rate_per_hour": 7,
                "service_time_minutes": 25,
                "capacity": 5,
            }],
        })

    def test_replications_are_reproducible_and_use_distinct_seeds(self) -> None:
        first = run_monte_carlo(self.scenario, 5)
        second = run_monte_carlo(self.scenario, 5)
        self.assertEqual(first, second)
        self.assertEqual(
            [run["seed"] for run in first["runs"]],
            [1234, 1235, 1236, 1237, 1238],
        )
        self.assertEqual(first["analysis"]["type"], "monte_carlo")
        self.assertEqual(first["analysis"]["replication_count"], 5)

    def test_metric_distributions_are_ordered_and_complete(self) -> None:
        report = run_monte_carlo(self.scenario, 6)
        self.assertIn("overall_mean_wait_minutes", report["statistics"])
        for distribution in report["statistics"].values():
            self.assertLessEqual(distribution["minimum"], distribution["p05"])
            self.assertLessEqual(distribution["p05"], distribution["median"])
            self.assertLessEqual(distribution["median"], distribution["p95"])
            self.assertLessEqual(distribution["p95"], distribution["maximum"])
            self.assertGreaterEqual(distribution["sample_std_dev"], 0.0)
        self.assertIn("not a confidence interval", report["analysis"]["interpretation"])

    def test_seed_schedule_wraps_at_supported_seed_limit(self) -> None:
        scenario = parse_scenario({
            "simulation_hours": 1,
            "seed": (2**63) - 1,
            "facilities": [{
                "name": "Wrap Test",
                "arrival_rate_per_hour": 0,
                "service_time_minutes": 30,
                "capacity": 1,
            }],
        })
        report = run_monte_carlo(scenario, 3)
        self.assertEqual(
            [run["seed"] for run in report["runs"]],
            [(2**63) - 1, 0, 1],
        )

    def test_rejects_invalid_replication_counts(self) -> None:
        with self.assertRaisesRegex(ValueError, "between 2 and 100"):
            run_monte_carlo(self.scenario, 1)
        with self.assertRaisesRegex(ValueError, "between 2 and 100"):
            run_monte_carlo(self.scenario, 101)
        with self.assertRaisesRegex(ValueError, "must be an integer"):
            run_monte_carlo(self.scenario, True)

    def test_rejects_excessive_total_expected_arrivals(self) -> None:
        high_demand = parse_scenario({
            "simulation_hours": 8,
            "seed": 1,
            "facilities": [{
                "name": "High Demand",
                "arrival_rate_per_hour": 5000,
                "service_time_minutes": 10,
                "capacity": 1000,
            }],
        })
        with self.assertRaisesRegex(ValueError, "total expected-arrival safety limit"):
            run_monte_carlo(high_demand, 26)


class CommandLineTests(unittest.TestCase):
    def test_cli_emits_valid_json(self) -> None:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(["--config", str(EXAMPLE), "--seed", "42"])
        self.assertEqual(code, 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["scenario"]["seed"], 42)

    def test_cli_emits_capacity_sensitivity_report(self) -> None:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main([
                "--config", str(EXAMPLE),
                "--capacity-multipliers", "0.5,1,1.5",
            ])
        self.assertEqual(code, 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["analysis"]["type"], "capacity_sensitivity")
        self.assertEqual(len(report["results"]), 3)

    def test_cli_emits_monte_carlo_report(self) -> None:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main([
                "--config", str(EXAMPLE),
                "--monte-carlo-replications", "3",
                "--seed", "42",
            ])
        self.assertEqual(code, 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["analysis"]["type"], "monte_carlo")
        self.assertEqual(report["scenario"]["base_seed"], 42)
        self.assertEqual(len(report["runs"]), 3)

    def test_cli_rejects_combined_analysis_modes(self) -> None:
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            code = main([
                "--config", str(EXAMPLE),
                "--capacity-multipliers", "0.5,1",
                "--monte-carlo-replications", "3",
            ])
        self.assertEqual(code, 2)
        self.assertIn("separate analysis modes", errors.getvalue())

    def test_cli_writes_output_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "nested" / "report.json"
            output_path.parent.mkdir(parents=True)
            output_path.write_text("stale report", encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(["--config", str(EXAMPLE), "--output", str(output_path)])
            self.assertEqual(code, 0)
            self.assertTrue(output_path.is_file())
            self.assertEqual(
                json.loads(output_path.read_text(encoding="utf-8"))["summary"]["facility_count"],
                3,
            )
            self.assertEqual(list(output_path.parent.glob(".*.tmp")), [])

    def test_cli_refuses_to_overwrite_input_scenario(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "scenario.json"
            original = json.dumps({
                "simulation_hours": 1,
                "seed": 4,
                "facilities": [{
                    "name": "Safe",
                    "arrival_rate_per_hour": 0,
                    "service_time_minutes": 30,
                    "capacity": 1,
                }],
            })
            config_path.write_text(original, encoding="utf-8")
            errors = io.StringIO()
            with contextlib.redirect_stderr(errors):
                code = main([
                    "--config", str(config_path),
                    "--output", str(config_path),
                ])
            self.assertEqual(code, 2)
            self.assertEqual(config_path.read_text(encoding="utf-8"), original)
            self.assertIn("must not overwrite", errors.getvalue())

    def test_cli_reports_invalid_config(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            invalid = Path(directory) / "invalid.json"
            invalid.write_text("{}", encoding="utf-8")
            errors = io.StringIO()
            with contextlib.redirect_stderr(errors):
                code = main(["--config", str(invalid)])
            self.assertEqual(code, 2)
            self.assertIn("error:", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
