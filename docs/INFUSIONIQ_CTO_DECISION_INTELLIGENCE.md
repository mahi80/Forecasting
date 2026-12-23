# InfusionIQ CTO decision-intelligence extension

## What this adds

- A protected decision-intelligence API at `GET /api/healthcare-decision-intelligence`.
- An operations copilot UI that diagnoses the largest modelled queue, identifies the peak-risk day and explains the scenario assumptions.
- Integer resource-mix search over additional chairs, nurses and pharmacy stations under a daily budget.
- OR-Tools CP-SAT selection over the simulated feasible candidate set when OR-Tools is installed. A deterministic bounded integer-search fallback keeps the demonstration usable without it.
- Paired baseline / alternative outcomes for mean waiting time and throughput.
- Editable illustrative cost assumptions and a financial impact estimate.
- Stress controls for demand uplift and unavailable nurses.
- A patient-mix and arrival-pattern extension to the synthetic DES.

## Synthetic data realism and honesty

The simulation now has:
- Morning and afternoon arrival waves plus background arrivals.
- A heterogeneous short / standard / extended treatment-complexity mix.
- Variable assessment, pharmacy preparation and infusion durations.
- Appointment cancellations and no-shows.
- Shared resource contention, waiting, overtime and time-in-centre measures.
- Seeded replications for repeatable scenario comparisons.

These choices create a more operationally plausible synthetic workload than uniform arrivals and a single treatment duration. **They are illustrative design assumptions, not empirical rates or a claim of calibration to a real infusion centre.** No public or facility patient-level dataset was used to estimate the distributions. The profile is labelled in the API response so the provenance is visible.

A CTO should be able to say that the workflow and stress scenarios look operationally credible enough to evaluate in a pilot—not that the numeric outputs are proven to match their facility. Facility realism requires anonymised historical appointments, actual arrival timestamps, treatment protocols/durations, staffing rosters, pharmacy prep timestamps, chair/equipment compatibility, cancellations/no-shows and discharge events.

## Optimisation formulation

The current decision engine searches a bounded integer set of additional chair, nurse and pharmacy-station counts. It rejects candidates over the daily budget, runs the same seeded simulation assumptions for each feasible mix and scores the candidates using:

`objective = mean_wait_minutes + 0.01 * incremental_daily_operating_cost`

If OR-Tools is present, CP-SAT selects the minimum-score feasible candidate from the simulation-evaluated set. Otherwise, deterministic enumeration selects the same minimum. This is a prototype capacity-mix optimiser; it does not yet schedule named staff, assign patients to compatible chairs, model shift rules, or optimise individual appointment slots. The objective weights and cost coefficients are editable/visible assumptions, not clinically validated utility functions.

## Financial model

The UI exposes editable chair-hour, nurse-hour, pharmacy-station-hour, overtime-hour, contribution-per-completed-visit and one-time implementation-cost assumptions. The API estimates incremental daily operating cost, incremental contribution, net daily impact and payback against the one-time setup cost where the modelled daily net impact is positive.

All default values are illustrative USD values. Replace them with facility finance-approved loaded labour costs, consumables, drug economics, payer/reimbursement assumptions and contribution margins. Increased throughput is not automatically revenue: payer authorisation, drug availability, clinical eligibility and demand must be considered before a real business case is made.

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
- CP-SAT selects among resource mixes evaluated by the simulation; it is not yet a detailed patient-to-chair / staff scheduling formulation.
- The copilot is deterministic scenario analysis, not a generative model trained on hospital operations.
- No live EHR, ADT, FHIR, HL7, pharmacy, workforce or IoT source is connected.
- No patient-level real data is included.
- The demo does not provide clinical recommendations or execute operational actions.
