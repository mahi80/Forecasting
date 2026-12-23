# InfusionIQ Patient-Flow Simulation Engine

## What this adds

The patient-flow simulation panel is integrated into the existing light-themed `/healthcare-simulator` showcase page. It adds a synthetic discrete-event simulation (DES) over the existing 14-day forecast horizon:

- Synthetic arrival waves (morning and afternoon peaks plus a small background component) booked inside each day's schedulable arrival window.
- A short / standard / extended treatment-complexity mix that varies preparation and infusion durations.
- Illustrative synthetic appointment cancellations and no-shows before arrival.
- Sequential assessment, pharmacy preparation, chair + nurse infusion treatment and discharge.
- Shared resource calendars for nurses, pharmacy preparation stations and infusion chairs.
- Stochastic service times drawn from bounded log-normal distributions.
- Seeded replications that are reproducible for identical inputs.
- Mean and P90 waiting-time indicators, daily throughput, chair utilisation, overtime, days with overtime, cancellation/no-show counts, mean time in centre and a stage queue breakdown.
- Daily simulation intervals (quantiles across synthetic replications) for mean waiting time and pooled intervals for mean wait and throughput.
- A daily flow table, an inspectable sample of up to 30 synthetic patient journeys from replication 1, and a deterministic resource snapshot derived from that sample.

The panel's nurse, pharmacy-station and replication sliders sit alongside the scenario controls. Infusion chairs, extra operating hours, demand change and occupancy duration stay synchronised with the scenario above through the page's existing client-side scenario event.

## Synthetic realism and honesty

The model uses illustrative design assumptions to produce a more operationally plausible synthetic workload than uniform arrivals and a single duration:

- Arrival pattern: morning and afternoon arrival waves plus a small background component.
- Treatment-complexity mix: short 34%, standard 43%, extended 23%. Complexity multipliers (0.58 / 1.0 / 1.62 before normalisation) are normalised so the overall expected duration remains close to the configured mean duration.
- Cancellations: 3% of scheduled appointments, sampled binomially per simulated day.
- No-shows: 6% of the remaining non-cancelled scheduled visits, sampled binomially per simulated day.

These rates, the complexity mix and the wave parameters are **illustrative design assumptions, not empirical estimates from a named facility or published facility dataset**. They are exposed top-level in the API response as `synthetic_profile`, including a `provenance` field, so the assumption status is visible to consumers. No public or facility patient-level dataset was used to fit them.

## API

`GET /api/healthcare-flow-simulation`

Query parameters:

| Parameter | Default | Bounds / meaning |
|---|---:|---|
| chairs | Forecast baseline | 1–40 infusion chairs |
| nurses | 8 | 1–40 nurses |
| pharmacists | 2 | 1–12 pharmacy preparation stations |
| demand_multiplier | 1.0 | 0.5–2.0 multiplier on forecast baseline scheduled visits |
| duration_multiplier | 1.0 | 0.5–2.0 multiplier on forecast occupancy duration |
| extra_operating_hours | 0.0 | 0–4 extra opening hours per day |
| replications | 30 | 5–100 seeded replications |
| seed | 42 | Reproducible random seed (normalised to `seed % 2**31` in `assumptions.seed`) |

Inputs are clamped to these bounds by `build_flow_simulation`. The endpoint uses the same role-based access requirement as the existing healthcare simulator (`viewer`, `operator` or `reviewer`).

### Response shape

- `model`: `"Resource-constrained patient-flow DES with synthetic arrival waves and treatment-complexity mix"`.
- `synthetic_profile`: `arrival_pattern`, `treatment_mix` (`{short: 0.34, standard: 0.43, extended: 0.23}`), `cancellation_rate` (0.03), `no_show_rate_of_remaining` (0.06) and `provenance`.
- `assumptions`: clamped `chairs`, `nurses`, `pharmacists`, `demand_multiplier`, `duration_multiplier`, `extra_operating_hours`, `replications`, `seed`.
- `summary`:
  - `mean_wait_minutes`, `p90_wait_minutes`
  - `mean_overtime_hours_per_day`, `mean_daily_throughput`
  - `mean_daily_cancellations`, `mean_daily_no_shows`
  - `mean_time_in_centre_minutes`
  - `assessment_queue_minutes`, `pharmacy_queue_minutes`, `chair_queue_minutes`
  - `mean_chair_utilisation_percent`, `days_with_overtime`
  - `mean_wait_ci_low`, `mean_wait_ci_high`, `throughput_ci_low`, `throughput_ci_high`
- `daily` (one row per forecast day, averaged across replications):
  - `date`, `scheduled`, `arrivals`, `cancellations`, `no_shows`, `completed`
  - `mean_wait_minutes`, `p90_wait_minutes`, `wait_ci_low`, `wait_ci_high`
  - `chair_utilisation_percent`, `treatment_hours`, `overtime_hours`
  - `mean_time_in_centre_minutes`, `assessment_queue_minutes`, `pharmacy_queue_minutes`, `chair_queue_minutes`
- `sample_timeline`: up to 30 synthetic visits from the first simulated day of replication 1. Each visit has `patient` (`SYN-###`), `arrival_hour`, `assessment_complete_hour`, `pharmacy_ready_hour`, `treatment_start_hour`, `discharge_hour`, `chair` (1-based), `complexity` (`short` / `standard` / `extended`) and `wait_minutes`.
- `resource_snapshot`: deterministic synthetic chairs, nurses and pharmacy stations inferred from the first replication's sample timeline (see below).
- `validation_status` and `disclaimer`: explicit synthetic-only and non-calibrated statements.

`assumptions.seed` is normalised (`int(seed) % (2 ** 31)`) and each replication uses `assumptions.seed + replication_index`.

## Model assumptions

### Arrivals and booking window

- Scheduled visits per day are `round(forecast baseline × demand_multiplier)`.
- Cancellations are sampled binomially at 3% of scheduled visits; no-shows are sampled binomially at 6% of the remaining scheduled visits. Expected arrivals are `scheduled − cancellations − no_shows`.
- Opening hours are the forecast day's operating hours (9 hours on weekdays, 6 on weekends) plus `extra_operating_hours`.
- Mean treatment duration is `max(0.5, forecast duration_hours × duration_multiplier)`.
- The schedulable arrival window is `max(1.0, open_hours − mean_treatment − 0.6)`, reserving the mean treatment length plus the mean assessment/pharmacy lead time before closing.
- Arrivals follow three synthetic waves centred at 22% (morning), 66% (afternoon) and 48% (background) of the arrival window, with spreads of 10%, 12% and 24% of the window (subject to minimum spreads of 0.35 h, 0.35 h and 0.5 h). Wave samples are clipped to `[0, arrival_window]` and sorted.
- Sampling waves **within the booking window** (rather than across the full opening hours) avoids artificial closing-time overtime in capacity-feasible scenarios. Queueing and long/extended treatments can still push discharge past closing.

### Stages, resources and service times

- Assessment uses the earliest-available nurse; pharmacy preparation uses the earliest-available pharmacy station in parallel; treatment requires both an earliest-available chair and an earliest-available nurse.
- Assessment duration is bounded log-normal (median 0.22 h, log-sd 0.22, clipped 0.10–0.55 h).
- Pharmacy preparation duration is complexity-dependent bounded log-normal: median `0.28 + 0.10 × complexity_index` h (short 0, standard 1, extended 2), log-sd 0.25, clipped 0.10–1.35 h.
- Treatment duration is bounded log-normal with median `max(0.5, mean_treatment × normalised_complexity_multiplier)` h, log-sd 0.24, clipped 0.5–6.0 h. Normalised multipliers are 0.580 / 1.000 / 1.620 divided by 0.9998, so the mix-weighted mean remains near the configured mean.
- Resource assignment is a greedy earliest-available scheduling approximation, not a full event-calendar with pre-emption, skill mix, breaks or compatibility rules.
- Waiting time is measured from arrival to infusion start and includes assessment and pharmacy queueing.
- Stage queue waits measure the delay at assessment start, pharmacy preparation start and treatment start after the upstream assessment/pharmacy steps; mean time in centre measures arrival to discharge.
- Overtime is the maximum daily `discharge_hour − open_hours`.

### Replications and simulation intervals

- Each replication simulates the full 14-day forecast independently with a seeded random generator.
- Daily rows are means across replications (P90 wait and the daily wait interval use quantiles across the per-replication daily values).
- The `*_ci_low` / `*_ci_high` fields are **2.5% / 97.5% quantiles across synthetic replications**. They are simulation ranges describing seeded model variability, **not confidence intervals estimated from real patient observations**.
- `days_with_overtime` counts forecast days whose mean simulated overtime exceeds zero.
- The synthetic anchor forecast payload is deterministic and cached per UTC day so repeated policy comparisons stay responsive while the 14-day horizon rolls with the calendar date.

### Resource snapshot

- `resource_snapshot.chairs`, `.nurses` and `.pharmacy_stations` are deterministic synthetic tiles inferred from the first replication's sample timeline.
- Chairs appearing in the sample are labelled `occupied` with the first sample patient assigned; others are `available`.
- The first `min(nurse_count, len(sample_timeline))` nurses are labelled `assigned` and the first `min(pharmacy_count, len(sample_timeline))` pharmacy stations `preparing`; the remainder are `available`. Nurse skill labels are placeholders.
- Because the sample covers up to 30 visits from the first simulated day, all chairs may appear as occupied in a busy run. This is a documented **snapshot of sample activity, not live or time-synchronised occupancy**.

### Demo RAG guardrails

The panel labels flow metrics with illustrative demo guardrails, not clinical or staffing standards:

- Mean wait to infusion: green ≤30 min, amber ≤60 min, red above 60 min.
- P90 daily wait: green ≤45 min, amber ≤90 min, red above 90 min.
- Mean daily overtime: green ≤0.5 h, amber ≤1.5 h, red above 1.5 h.
- Chair utilisation: green ≤85%, amber ≤95%, red above 95%.

The overall panel chip is the highest severity across those four indicators.

## Important limitations

This is a prototype discrete-event simulation, not a validated operational digital twin.

- All arrivals, durations, cancellation/no-show rates and the complexity mix are synthetic and illustrative; they are not calibrated against a real facility dataset.
- Cancellations and no-shows are simplified daily binomial draws applied before arrivals, not appointment-level predictors and not rescheduling/backfill behaviour.
- It does not model treatment-specific protocols, acuity, skill mix, chair/equipment compatibility, staff breaks, shift handovers, drug inventory or shortages, lab readiness, clinical prioritisation or emergency interruptions.
- The pharmacy queue is an aggregate preparation resource, not a medication safety or compounding workflow.
- The model is a simplified resource-constrained flow scheduler; it is not a full event-calendar engine with complex pre-emption or dynamic re-routing.
- The resource snapshot is derived from sample journeys, not live occupancy, and nurse skills are placeholders.
- Simulation intervals are synthetic replication quantiles, not empirical confidence intervals.
- No EHR, FHIR, HL7, scheduling, staffing, pharmacy or IoT connection is implemented.
- Results must not be used for clinical decisions, live staffing directives or patient scheduling.

## Validation before real use

A facility pilot should supply approved de-identified operational event data, define process states and resource rules with clinical and operations owners, estimate arrival patterns, treatment mix, service times and cancellation/no-show rates from historical data, calibrate and validate queue/wait-time and throughput outputs against held-out periods, perform sensitivity analysis, and establish privacy, access, audit and human-approval controls. See also [InfusionIQ Operations Twin](INFUSIONIQ_OPERATIONS_TWIN.md) and [CTO Decision Intelligence](INFUSIONIQ_CTO_DECISION_INTELLIGENCE.md).
