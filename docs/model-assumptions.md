# Model assumptions and responsible use

## Intended use

NHSE provides a small, deterministic-by-seed simulation for exploring how aggregate arrival demand, mean service duration, and parallel service positions interact. It is suitable for software demonstrations, learning, and early operational scenario discussions. It is not a validated planning model for real facilities or a source of clinical guidance.

## Model boundary

Each facility is an independent multi-server queue. The model generates synthetic arrivals from a Poisson process with the configured mean rate. Service durations are generated from an exponential distribution with the configured mean. Patients enter a single FIFO queue when all service positions are occupied. Facilities do not share staff, beds, supplies, or demand.

New arrivals are admitted only during the configured simulation window. After the window closes, the simulator completes the queue and any active services. This drain period ensures that every generated arrival is counted as completed. Capacity utilization is clipped to service time inside the original arrival window; the drain period is reported separately. Arrival and service times use separate seeded random streams. This makes the arrival event sequence identical when capacity is changed in a sensitivity run, while service durations remain reproducible independently of arrival generation.

## Outputs

- **Total wait:** sum of queue waiting minutes over all generated arrivals.
- **Mean wait:** total queue wait divided by all arrivals, including those with zero wait.
- **95th percentile wait:** nearest-rank estimate of the 95th percentile of all generated queue waits.
- **Patients waited:** number of arrivals with a strictly positive queue wait.
- **Maximum queue:** largest observed count of waiting arrivals at a single event time.
- **Busy minutes in window:** total service time overlapping the original arrival window, excluding service time after the window closes.
- **Capacity utilization:** total service time inside the arrival window divided by facility capacity multiplied by the arrival-window duration. The scenario-level value is calculated from summed busy minutes and summed capacity-minutes, not from rounded facility percentages.
- **Throughput:** number of completed services divided by the configured simulation-window hours. Completions during the drain period remain in the numerator.
- **Drain time:** time from the end of the arrival window to the final service completion.

The random seed makes a run repeatable within the same implementation and runtime. Both Python and C++ use independent arrival and service random streams. Capacity sensitivity runs reuse those streams across capacity levels, keeping arrivals fixed so the effect of capacity can be compared under the same demand sample. Python and C++ use different standard random-number implementations, so their exact patient counts and metrics are not expected to match for the same numeric seed.

## Deliberate exclusions

The current model does not represent patient-level records, protected health information, clinical acuity, triage or priority queues, diagnosis, treatment, mortality, quality of care, referrals, transfers, staff shift changes, distinct bed categories, diagnostics, operating theatres, medicine or equipment inventory, geographic travel, socioeconomic factors, financing, or policy effects. It does not estimate outcomes for real populations.

## Responsible use

Use synthetic, non-identifiable aggregate inputs. Do not enter patient names, medical record numbers, contact details, dates of birth, free-text clinical notes, or other identifiable health information. Do not use the output to allocate real care, set clinical thresholds, evaluate individual clinicians, or make decisions about an individual patient.

Any use for real-world system planning requires domain review, suitable and lawfully governed data, calibration, external validation, uncertainty analysis, sensitivity analysis, and explicit review by the relevant health-system authorities. The included scenario is illustrative and is not a representation of any real hospital or region.
