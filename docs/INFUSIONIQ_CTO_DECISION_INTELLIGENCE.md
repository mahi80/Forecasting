# InfusionIQ CTO Decision Intelligence

## What this adds

- A protected decision-intelligence API at `GET /api/healthcare-decision-intelligence`.
- An operations copilot panel on the light-themed `/healthcare-simulator` page that diagnoses the largest modelled queue, identifies the peak-risk day and explains the scenario assumptions.
- Bounded integer resource-mix search over additional chairs, nurses and pharmacy stations under a daily budget.
- OR-Tools CP-SAT selection over the simulated feasible candidate set when OR-Tools is installed; a deterministic bounded integer-search fallback keeps the demonstration usable without it.
- Paired baseline / alternative outcomes for mean waiting time and throughput.
- Editable illustrative cost assumptions and a financial impact estimate.
- Stress controls for demand uplift and unavailable nurses (the UI subtracts unavailable nurses before requesting the scenario).
- A patient-mix and arrival-pattern extension to the synthetic DES.

## Synthetic data realism and honesty

The simulation now has:

- Morning and afternoon arrival waves plus background arrivals, clipped to the schedulable arrival window.
- A heterogeneous short / standard / extended treatment-complexity mix (34% / 43% / 23%).
- Variable assessment, pharmacy preparation and infusion durations.
- Illustrative synthetic appointment cancellations (3%) and no-shows (6% of remaining scheduled visits).
- Shared resource contention, waiting, overtime and time-in-centre measures.
- Seeded replications for repeatable scenario comparisons.

These choices create a more operationally plausible synthetic workload than uniform arrivals and a single treatment duration. **They are illustrative design assumptions, not empirical rates or a claim of calibration to a real infusion centre.** No public or facility patient-level dataset was used to estimate the distributions. The profile is labelled in the API response (`synthetic_profile`, including `provenance`) so the assumption status is visible.

A CTO should be able to say the workflow and stress scenarios look operationally credible enough to evaluate in a pilot — not that the numeric outputs are proven to match their facility. Facility realism requires anonymised historical appointments, actual arrival timestamps, treatment protocols/durations, staffing rosters, pharmacy prep timestamps, chair/equipment compatibility, cancellations/no-shows and discharge events.

## Optimisation formulation

The decision engine searches a bounded integer set of additional chair, nurse and pharmacy-station counts:

- `extra_chairs ∈ {0..4}`, `extra_nurses ∈ {0..4}`, `extra_pharmacy_stations ∈ {0..2}` (75 combinations before the budget filter).
- Incremental daily resource cost uses an illustrative 9-hour operating-day basis:
  `9 × (42 × extra_chairs + 48 × extra_nurses + 36 × extra_pharmacy_stations)` USD at default rates. (The 9-hour basis is a fixed costing assumption even though forecast weekend days use 6 operating hours.)
- Candidates with incremental daily cost above `budget_per_day` (default 1800 USD) are rejected. At the default budget, 32 of the 75 mixes are feasible.
- Each feasible mix is simulated with the same seeded synthetic assumptions and synthetic anchor forecast. Candidate search uses `min(requested_replications, 5)` replications (i.e. 5, the minimum allowed) to keep the interactive endpoint responsive.
- Candidate objective:
  `objective = mean_wait_minutes + 0.01 × (incremental_daily_resource_cost + estimated_overtime_cost)`
  where `estimated_overtime_cost = mean_overtime_hours_per_day × overtime_hour_cost`.
- If OR-Tools is installed, CP-SAT selects the minimum-score feasible candidate from the simulation-evaluated set (with a deterministic index tie-break). Otherwise deterministic enumeration selects the same minimum and the `solver` label reports the fallback. If no candidate fits the budget (defensive branch), a zero-addition fallback row is returned so the response shape stays stable.
- The recommended policy excludes the embedded simulation payload and is re-simulated with the caller's full replication count (clamped 5–30) and the same seed for paired outcome deltas.

This is a prototype capacity-mix optimiser; it does not schedule named staff, assign patients to compatible chairs, model shift rules, or optimise individual appointment slots. The objective weights and cost coefficients are visible/editable assumptions, not clinically validated utility functions.

## Financial model

The API and UI expose editable chair-hour, nurse-hour, pharmacy-station-hour, overtime-hour, contribution-per-completed-visit and one-time implementation-cost assumptions. Defaults are illustrative USD values:

- `chair_hour`: 42.0
- `nurse_hour`: 48.0
- `pharmacy_station_hour`: 36.0
- `overtime_hour`: 72.0
- `contribution_per_completed_visit`: 185.0
- `one_time_setup_cost`: 5000.0

Cost overrides are clipped to 0–10,000; setup cost to 0–1,000,000; budget to 0–10,000.

The API estimates:

- `incremental_operating_cost_per_day` = chosen incremental daily resource cost + change in modelled overtime cost versus baseline.
- `estimated_incremental_contribution_per_day` = `max(0, alternative throughput − baseline throughput) × contribution_per_completed_visit`.
- `estimated_overtime_cost_delta_per_day` = alternative overtime cost − baseline overtime cost.
- `estimated_net_impact_per_day` = incremental contribution − incremental operating cost.
- `estimated_payback_days` = `one_time_setup_cost / net_daily_impact` when the modelled daily net impact is positive and setup cost is positive; `0.0` if setup cost is zero and impact positive; otherwise `null`.

All default values are illustrative USD values. Replace them with facility finance-approved loaded labour costs, consumables, drug economics, payer/reimbursement assumptions and contribution margins. Increased throughput is not automatically revenue: payer authorisation, drug availability, clinical eligibility and demand must be considered before a real business case is made.

## Risk and bottleneck explanation

- Bottlenecks rank the baseline mean queue delays at assessment, pharmacy preparation and infusion chair / nurse synchronisation.
- The peak day is the forecast day with the highest modelled mean wait.
- Risk level: `HIGH` when peak P90 wait ≥ 90 minutes or peak daily overtime ≥ 2 hours; `WATCH` when peak P90 wait ≥ 45 minutes; otherwise `MODERATE`.
- The response includes a text explanation and suggested scenario experiments; these are deterministic rule-based diagnostics, not generative or clinical advice.

## API

`GET /api/healthcare-decision-intelligence`

Protected by the same roles as the simulator (`viewer`, `operator` or `reviewer`).

Query parameters:

| Parameter | Default | Meaning |
|---|---:|---|
| chairs | Forecast baseline | Base infusion chairs (1–40 after clamping) |
| nurses | 8 | Base nurses |
| pharmacists | 2 | Base pharmacy stations |
| demand_multiplier | 1.0 | Demand multiplier on forecast baseline |
| duration_multiplier | 1.0 | Occupancy duration multiplier |
| extra_operating_hours | 0.0 | Extra operating hours per day |
| replications | 10 | Baseline / paired replications (clamped 5–30; candidate search uses 5) |
| seed | 42 | Reproducible seed |
| budget_per_day | 1800.0 | Incremental daily resource budget (USD, clipped 0–10,000) |
| one_time_setup_cost | 5000.0 | One-time implementation cost (USD, clipped 0–1,000,000) |
| chair_hour_cost | 42.0 | Maps to cost override `chair_hour` |
| nurse_hour_cost | 48.0 | Maps to cost override `nurse_hour` |
| pharmacy_station_hour_cost | 36.0 | Maps to cost override `pharmacy_station_hour` |
| overtime_hour_cost | 72.0 | Maps to cost override `overtime_hour` |
| contribution_per_visit | 185.0 | Maps to cost override `contribution_per_completed_visit` |

Response keys:

- `data_label`: `"Synthetic operational scenario"`
- `synthetic_profile`: synthetic arrival/treatment/attrition assumptions and provenance
- `baseline`: baseline `mean_wait_minutes`, `p90_wait_minutes`, `mean_daily_throughput`, `mean_overtime_hours_per_day`
- `risk_assessment`: `risk_level`, `peak_date`, `peak_p90_wait_minutes`, `primary_bottleneck`, `bottleneck_wait_minutes`, `explanation`, `actions_to_test`
- `bottlenecks`: ranked stage mean queue delays
- `optimisation`: `solver`, `objective`, `feasible_policy_count`, `recommended_policy`, `ranked_alternatives`
- `impact`: `mean_wait_minutes_delta`, `throughput_delta_per_day`
- `financial`: currency, cost/contribution deltas, net impact, setup cost, payback days, assumptions, note
- `model_trust`: `data_status` (`"SYNTHETIC — NOT FACILITY CALIBRATED"`), `replications`, `search_replications`, `seed`, `reproducible`, `validation_required`

### Performance behaviour

A default call (`chairs=10, nurses=8, pharmacists=2, demand_multiplier=1.2, replications=10, budget_per_day=1800, seed=42`) takes roughly 3–4 seconds locally when OR-Tools is installed: the baseline and paired re-simulation run with 10 replications while 32 feasible candidate policies are evaluated with 5 replications each. The synthetic anchor forecast payload is cached per UTC day, so repeated calls avoid rebuilding the synthetic history. Lower `replications` and tighter budgets reduce the work further.

## Trust, validation and deployment gates

Before a live pilot:

1. Obtain de-identified facility event data and data-owner approval.
2. Define canonical appointment, encounter, treatment, chair, staff and medication identifiers.
3. Fit distributions by treatment family, weekday, shift and patient-flow stage.
4. Validate arrival and service-time distributions with operations, nursing and pharmacy owners.
5. Backtest forecast error, queue wait, throughput, overtime and utilisation on held-out weeks.
6. Calibrate prediction intervals and compare simulation outputs to actual observed distributions.
7. Run sensitivity analysis and document where the model is fragile.
8. Add secure ingestion, freshness / reconciliation monitoring, RBAC, audit logs and model versioning.
9. Keep recommendations human-approved; do not autonomously change schedules or clinical workflows.

## Important limitations

- The current DES is a resource-availability approximation, not a full event-calendar engine with treatment compatibility and shift rosters.
- CP-SAT selects among resource mixes evaluated by the simulation; it is not a detailed patient-to-chair / staff scheduling formulation.
- Candidate search uses 5 replications; rankings are illustrative and can change under different seeds or larger replication counts.
- The 9-hour/day cost basis is a fixed convention and does not vary by weekday/weekend operating hours.
- Cost rates, contribution per visit and the objective weighting are illustrative assumptions, not finance- or clinically validated values.
- The copilot is deterministic scenario analysis, not a generative model trained on hospital operations.
- No live EHR, ADT, FHIR, HL7, pharmacy, workforce or IoT source is connected.
- No patient-level real data is included.
- The demo does not provide clinical recommendations or execute operational actions.

See also [Patient-flow simulation guide](INFUSIONIQ_PATIENT_FLOW_SIMULATION.md) and [Operations twin guide](INFUSIONIQ_OPERATIONS_TWIN.md).
