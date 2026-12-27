# NHSE: National Health Systems Simulation Environment

NHSE is a lightweight, reproducible **aggregate health-facility capacity simulator**. It explores how arrival demand, average service duration, and parallel service capacity affect queues and waiting times across independent facilities.

The Python runner accepts a multi-facility JSON scenario. A standalone C++17 runner provides a single-facility command-line simulation. Both use the same high-level assumptions and report the same categories of operational metrics.

> **Scope and safety:** NHSE is an operational-planning and educational simulator. It is not a clinical decision-support system, does not recommend diagnoses or treatments, and must not be used to make patient-care decisions. The example data is synthetic. Do not enter identifiable patient information.

## Features

- Discrete-event simulation of independent health facilities.
- Poisson arrivals, exponentially distributed service durations, FIFO waiting queues, and configurable parallel capacity.
- Reproducible runs with independent arrival and service random streams.
- Capacity sensitivity analysis using common arrival events across capacity levels.
- Seeded Monte Carlo replications with empirical variability summaries for system-level metrics.
- Mean and 95th-percentile waiting time, patients who waited, peak queue, busy minutes, capacity utilization, throughput, and post-window drain time.
- Strict JSON validation, bounded scenario size, actionable CLI errors, and JSON reports.
- Python unit/CLI tests, C++17 build checks, CTest, and GitHub Actions CI.
- Non-root Docker image for the Python command-line runner.

## Requirements

- Python 3.11 or newer. No third-party Python runtime packages are required.
- CMake 3.20 or newer and a C++17 compiler (GCC, Clang, or MSVC) for the C++ runner.
- Docker Engine or Docker Desktop for optional container use.

## Quick start: Python

Run the included synthetic scenario from the repository root:

~~~bash
python main.py
~~~

Write the report to a JSON file:

~~~bash
python main.py --config examples/scenario.json --output reports/example-report.json
~~~

Override the scenario seed without editing the configuration:

~~~bash
python main.py --config examples/scenario.json --seed 42
~~~

Compare facility capacity at 50%, 100%, 150%, and 200% of the configured level:

~~~bash
python main.py --config examples/scenario.json --capacity-multipliers 0.5,1,1.5,2 --output reports/capacity-sensitivity.json
~~~

Capacity multipliers must be strictly increasing, with 2 to 12 values from greater than 0 through 10. Each facility's scaled capacity is rounded up to the next whole service position and must remain at or below 10,000. The analysis uses the same seeded arrival and service streams across levels so capacity changes do not change the generated arrival events. The report contains one summary and one facility-result set for every multiplier; it is intended for side-by-side scenario comparison, not as a statistical confidence interval.

Run 50 seeded replications to inspect run-to-run variability:

~~~bash
python main.py --config examples/scenario.json --monte-carlo-replications 50 --seed 42 --output reports/monte-carlo-report.json
~~~

Monte Carlo replication counts must be from 2 to 100. The analysis is bounded to 1,000,000 total expected arrivals across all replications. The capacity-sensitivity and Monte Carlo analysis modes cannot be combined in one invocation.

Without --output, the complete report is written to standard output. File reports are written through a temporary file in the destination directory and atomically replaced after the write completes. The CLI refuses to use the same resolved path for --config and --output, protecting the source scenario. Successful runs return exit code 0. Invalid input or I/O errors return exit code 2 and write an error message to standard error.

## Scenario configuration

The default file is examples/scenario.json. Each scenario contains an arrival window, a non-negative seed, and one or more facilities:

~~~json
{
  "simulation_hours": 24,
  "seed": 20261223,
  "facilities": [
    {
      "name": "Urban General Hospital",
      "arrival_rate_per_hour": 12,
      "service_time_minutes": 45,
      "capacity": 12
    }
  ]
}
~~~

| Field | Meaning | Validation |
|---|---|---|
| simulation_hours | Duration of the arrival window | Greater than 0, at most 8,760 hours |
| seed | Non-negative random seed | Integer from 0 to 9,223,372,036,854,775,807 |
| facilities | Independent facility configurations | 1 to 100; names must be unique |
| name | Facility label | Non-empty string, up to 80 characters |
| arrival_rate_per_hour | Average arrivals per hour | Number from 0 to 1,000,000 |
| service_time_minutes | Mean service duration | Greater than 0, at most 10,080 minutes |
| capacity | Parallel service positions | Integer from 1 to 10,000 |

The total expected demand for a scenario is capped at 100,000 arrivals. The runtime also stops a facility that exceeds 250,000 realized arrivals. These are simulator safety limits, not health-system standards.

Scenario files are limited to 1 MiB. Duplicate JSON object keys are rejected at every nesting level rather than silently taking the last value. Unknown or missing fields, duplicate facility names, non-finite values, invalid types, and out-of-range values are rejected. Boolean values are not accepted as numbers.

## Understanding the report

The Python runner returns a model identifier, the input scenario, an overall summary, and one result record per facility. The C++ runner returns the same metric categories for one facility.

| Metric | Meaning |
|---|---|
| arrivals | Synthetic arrivals during the configured arrival window |
| completed | Arrivals whose simulated service completed, including the drain period |
| patients_waited | Arrivals with a queue wait greater than zero |
| total_wait_minutes | Sum of all queue waiting time for the facility |
| mean_wait_minutes | Average queue wait across all arrivals, including zero waits |
| p95_wait_minutes | Nearest-rank 95th percentile of queue wait |
| max_queue_length | Largest number of arrivals waiting at one time |
| busy_minutes_in_window | Total service minutes overlapping the configured arrival window |
| capacity_utilization | Service busy time inside the arrival window divided by available capacity time |
| throughput_per_hour | Completed services divided by configured simulation hours |
| drain_time_minutes | Time after the arrival window needed to finish queued and active services |

The scenario summary includes total_wait_minutes, total_busy_minutes_in_window, and overall_capacity_utilization. Overall mean wait is calculated from summed total wait divided by summed arrivals. Overall utilization is computed from summed busy minutes divided by the summed capacity-minutes across facilities, rather than by averaging facility percentages. New arrivals stop at the end of the configured window. Existing demand is then drained so every generated arrival has a completed service record. Utilization counts only service time inside the arrival window; drain time is reported separately.

## Monte Carlo variability analysis

The optional `--monte-carlo-replications COUNT` mode repeats the complete multi-facility scenario with deterministic, consecutive seeds beginning at the scenario seed (or the value supplied with `--seed`). It reports each replication's system-level summary and distribution statistics for arrivals, completed services, patients who waited, mean waiting time, total waiting time, capacity utilization, busy minutes, and maximum queue length. Distribution summaries include the arithmetic mean, sample standard deviation, median, and nearest-rank 5th and 95th percentiles.

The analysis requires 2 to 100 replications and caps total expected arrivals across all replications at 1,000,000. Every individual run remains subject to the existing scenario and runtime limits. A fixed seed and replication count produce the same report.

The spread is descriptive variability generated by this simulator under its configured Poisson-arrival, exponential-service, FIFO, and independent-facility assumptions. It is not a confidence interval, calibrated forecast, probability of a real-world outcome, or evidence of national health-system performance. It does not model patient acuity, clinical outcomes, or patient-level care. Use locally validated operational data and domain review before using any model for real planning.

The Monte Carlo mode is separate from `--capacity-multipliers`; run the analyses independently to avoid mixing two different experimental dimensions. See [docs/monte-carlo-analysis.md](docs/monte-carlo-analysis.md) for methodology and interpretation.

## C++17 runner

Configure and build:

~~~bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
~~~

Run a single-facility scenario:

~~~bash
./build/nhse-cpp --hours 24 --arrival-rate 12 --service-minutes 45 --capacity 12 --seed 20261223
~~~

The --capacity argument accepts a digit-only integer from 1 through 10,000; decimal or exponent notation is rejected. Both Python and C++ use separate seeded random streams for arrivals and service durations; exact numeric outputs can still differ because their standard random-number generators differ. On Windows, the executable is typically build\Release\nhse-cpp.exe when using a multi-configuration generator. Use --help to display supported options.

## Tests and lint

Run the Python lint and test checks (Ruff is installed only for linting):

~~~bash
python -m pip install "ruff==0.17.8"
ruff check main.py nhse tests
python -m unittest discover -s tests -v
~~~

Run the C++ build and CTest suite (including negative argument and resource-limit cases):

~~~bash
cmake -S . -B build
cmake --build build --parallel
ctest --test-dir build --output-on-failure
~~~

GitHub Actions runs Python lint, compilation, tests, and the example scenario; it also builds the C++ runner and executes CTest for pushes to main and pull requests targeting main.

## Docker

Build the local image:

~~~bash
docker build -t nhse:local .
~~~

Run the included example:

~~~bash
docker run --rm nhse:local
~~~

Run a custom scenario by mounting a read-only configuration file:

~~~bash
docker run --rm \
  -v "$(pwd)/examples:/app/examples:ro" \
  nhse:local --config examples/scenario.json --seed 42
~~~

The container runs as a non-root user. It is a one-shot command-line runner; it does not start a web server or expose a network port. No registry publishing or hosted deployment is configured.

## Architecture

- main.py: command-line entry point, config loading, standard simulation, capacity sensitivity analysis, and JSON output.
- nhse/simulation.py: scenario validation, independent seeded event streams, FIFO service queues, sensitivity analysis, and facility/scenario metrics.
- nhse/monte_carlo.py: bounded seeded replications and empirical metric-distribution summaries.
- main.cpp: standalone C++17 single-facility event simulator.
- examples/scenario.json: synthetic multi-facility input.
- tests/: Python unit and CLI tests.
- CMakeLists.txt: C++ build and CTest definitions.
- .github/workflows/ci.yml: GitHub Actions validation.

## Model assumptions and limitations

Facilities are modeled independently. Arrivals are Poisson, service durations are exponential, service positions are interchangeable, and waiting demand is served FIFO. The model does not represent clinical acuity, triage priority, referrals, transfers, staff rosters, bed types, diagnostics, supply chains, geography, costs, outcomes, or interactions between facilities. It has not been calibrated or validated against national or facility-level operational data.

See docs/model-assumptions.md for the model boundary, metric definitions, and responsible-use guidance.

## Configuration and environment

No environment variables or third-party runtime services are required. .env.example is informational; simulation settings belong in the JSON scenario or command-line flags.

## Troubleshooting

- Invalid JSON: check commas, quotation marks, braces, and UTF-8 encoding.
- Missing or unknown fields: compare the file with the schema above. Field names are case-sensitive.
- Safety limit: reduce the combined expected demand, number of facilities, or simulation duration.
- cmake command not found: install CMake 3.20 or newer, or use only the Python runner.
- C++ compiler error: confirm that a C++17-capable compiler is installed and visible to CMake.
- Docker permission error for a mounted output file: write to standard output or mount a host directory writable by the container's non-root user.

## Project status

The current release scope is an aggregate queue-capacity simulator, not a nationwide calibrated digital twin. See PLAN.md, PROGRESS.md, and CHANGELOG.md for delivery status and changes.
