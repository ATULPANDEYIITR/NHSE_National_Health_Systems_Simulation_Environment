# Changelog

All notable changes to this project are documented here.

## [Unreleased]

### Improved

- Reject duplicate JSON object keys and scenario files larger than 1 MiB.
- Derive bounded per-facility random seeds safely, including maximum supported scenario seeds.
- Write report files atomically and prevent overwriting the scenario input.
- Add regression tests for overflow, duplicate keys, oversized files, output safety, and C++ argument limits.
- Parse C++ capacity arguments as digit-only integers to avoid floating-point rounding of decimal inputs.

## [0.1.0] - 2026-12-23

### Added

- Python discrete-event simulation for independent health facilities.
- Standalone C++17 single-facility simulation runner.
- JSON scenario validation and synthetic three-facility example.
- Queue, waiting-time, utilization, throughput, and drain metrics.
- Python unit/CLI tests and CMake/CTest checks.
- GitHub Actions CI for Python and C++ validation.
- Non-root Docker image for the Python command-line runner.
- README, model assumptions, delivery plan, progress log, and environment example.

### Security and scope

- Added input type/range checks and bounded simulation demand.
- Documented the synthetic-data-only boundary and non-clinical intended use.
- Kept runtime dependencies to the Python and C++ standard libraries.
