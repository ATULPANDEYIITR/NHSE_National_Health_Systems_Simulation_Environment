# NHSE delivery plan

## Definition of done

- [x] Infer and document a narrow project scope consistent with the repository name: aggregate health-facility demand and capacity simulation.
- [x] Provide a reproducible multi-facility Python simulator and a single-facility C++17 runner.
- [x] Validate scenario structure, data types, numeric bounds, duplicate names, and simulation size.
- [x] Report arrivals, completions, waiting-time statistics, queue peaks, busy minutes, utilization, throughput, and drain time.
- [x] Provide reproducible capacity sensitivity analysis using common arrival events across capacity levels.
- [x] Report total wait and busy service minutes, with weighted scenario-level aggregates.
- [x] Validate that the C++ executable emits parseable JSON with required summary and facility metrics in CI.
- [x] Include synthetic example configuration and responsible-use/model assumptions documentation.
- [x] Add Python unit and CLI tests plus C++ build/CTest checks.
- [x] Add GitHub Actions CI for Python and C++ validation.
- [x] Add a non-root Docker image definition for the command-line Python runner.
- [x] Document setup, usage, configuration, architecture, deployment, and troubleshooting.
- [x] Update changelog, environment example, ignore rules, plan, and progress records.
- [x] Confirm GitHub Actions passes on the capacity-analysis and test-fixture commits (run #7, latest verified head 1513e84).
- [ ] Create and push the requested `backup-before-agent` tag and a release tag.
- [ ] Perform a fresh remote clone from the execution workspace and repeat README-only verification.

## Prioritized milestones

1. **P0 - Scope and safety:** define the aggregate queue model, synthetic data boundary, and input/resource limits.
2. **P1 - Core simulation:** implement the Python reference runner and equivalent C++17 single-facility runner.
3. **P2 - Verification:** test validation, reproducibility, zero arrivals, queueing, drain behavior, CLI output, and C++ build behavior.
4. **P3 - Delivery:** document operation, add CI, and provide a local container build.
5. **P4 - Remote release checks:** complete hosted CI, create required tags, and perform a clean remote-clone verification.

P0-P3 and hosted CI are complete through run #7. The current refinement adds common-random-number capacity sensitivity analysis, independent arrival/service streams in both implementations, total-wait and busy-minute aggregates, model-v2 reporting, and C++ JSON-report integration verification. Tag creation is blocked by the connected GitHub operation set, and a fresh shell clone is blocked by outbound DNS in the execution workspace. See `PROGRESS.md`.
