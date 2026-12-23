# InfusionIQ Capacity Simulator, OR-Tools Optimisation and Bottleneck Intelligence

## What it demonstrates

`/healthcare-simulator` is the what-if lab inside the InfusionIQ healthcare showcase. It uses the same reproducible synthetic infusion operations series as the command centre and adds:

- Interactive chair count, additional operating hours, demand uplift/reduction, and average chair occupancy duration controls.
- Live P50, P80 and P95 chair-hour demand, available capacity, utilisation and capacity-gap recalculations.
- Baseline-versus-scenario comparison, with a light RAG status for each scenario.
- Bottleneck intelligence: a primary binding constraint, five constraint signals, sensitivity levers, peak pressure days, and explicit data gaps.
- An OR-Tools CP-SAT capacity optimiser that selects a target-aligned chair and day-specific extra-hours plan.
- A patient-flow discrete-event simulation engine integrated on the same page as section 06 (see [Patient-flow simulation guide](INFUSIONIQ_PATIENT_FLOW_SIMULATION.md)).

All figures are illustrative synthetic planning estimates. They are not a live facility forecast, clinical prediction, or validated operational recommendation.

## Forecast method and quantiles

The API generates the deterministic 900-day synthetic infusion operations series (seed 42) and shifts the dates so the history ends on the previous UTC day.

The reference forecast is the average of up to four recent observations for the same weekday. Quantile offsets are empirical quantiles (P50, P80, P95) of one-week-ahead attended-visit residuals from the last 180 synthetic observations:

- residual = observed attended visits − attended visits seven days earlier
- quantile demand = max(0, weekday reference + empirical residual quantile)

These are demonstration quantiles calibrated on synthetic residuals. They are not facility-calibrated prediction intervals and not a production model.

Default chairs and occupancy duration are the median staffed-chair count and median occupancy duration from the most recent 28 synthetic days. Synthetic operating hours are 9.0 on weekdays and 6.0 on weekends.

## Scenario formulas

For each forecast day and scenario:

- demand chair-hours = demand quantile × (1 + uplift) × scenario occupancy duration
- available chair-hours = scenario chairs × (synthetic weekday operating hours + scenario additional hours)
- utilisation = demand chair-hours / available chair-hours × 100
- P80 capacity gap = max(0, P80 demand chair-hours − available chair-hours), summed over the 14-day horizon
- P95 pressure day = a day with P95 utilisation ≥ 90% or above available capacity

The baseline uses default chairs and duration with no uplift and no additional hours.

### RAG scenario status

- **Action watch (red):** any P80 capacity gap or P95 utilisation at or above 100%.
- **Attention (amber):** P95 pressure days present or average P50 utilisation at or above 90%.
- **Within reference (green):** neither condition triggered.

### Bottleneck intelligence

`build_bottleneck_intelligence` derives a primary bottleneck from the evaluated scenario:

- `peak_window` — concentrated peak-day pressure
- `chair_capacity` — P80 demand exceeds planned chair-hours
- `tail_pressure` — adequate median capacity but high P95 tail exposure
- `tight_headroom` — thin headroom under P50/P80 even without a current P80 gap
- `none` — within reference

It also returns five constraint cards (chair capacity, operating-hours coverage, demand uplift sensitivity, P95 tail exposure, occupancy duration leverage), sensitivity levers, the top pressure days, and data gaps not modelled today (pharmacy scheduling, staffing skill mix and breaks, chair compatibility and turnover, appointment sequencing). These are decision-support prompts grounded in the aggregate calculator; they do not claim to model those operational systems.

## OR-Tools CP-SAT capacity optimisation

`POST /api/healthcare-simulator/optimize` uses Google OR-Tools CP-SAT (`ortools` is installed from `requirements.txt` and the trimmed Render requirements). The optimiser targets **P80** demand over the 14-day horizon.

Decision structure:

- Candidate total chair counts are enumerated from the default chair count up to 24.
- For each candidate, CP-SAT chooses day-specific extra operating time in half-hour increments (0–8 slots, up to +4 hours/day) and unserved demand slack.
- Capacity for day *i* is `chairs × (base_hours[i] + slots[i] × 0.5)`.
- Shortage on day *i* is at least `P80 chair-hour demand[i] − capacity[i]`.
- The solver minimises extra-hour cost plus shortage penalty for that chair count; the lowest-objective candidate across the chair range is returned.

Illustrative planning cost units (not prices, tariffs or real staffing costs):

| Item | Cost units |
| --- | --- |
| Each added chair | 45 per day |
| Each extra operating hour | 65 |
| Unserved P80 chair-hour shortage | 500 penalty per hour |

The response reports solver status (`OPTIMAL` or `FEASIBLE`), wall time, candidates evaluated, baseline versus plan gap, added chairs, total extra hours, days with extra hours, P80 coverage, incremental cost, shortage penalty, total objective, and a day-by-day schedule. Bounds come from `ScenarioRequest` (`chairs` 4–24, `extra_hours` 0–4, `demand_uplift_percent` −20–40, `avg_duration_hours` 1.5–4). `CAPACITY_OPTIMIZER_MAX_SECONDS` (default 2.0) caps total solver time, split across chair candidates.

All healthcare simulator API endpoints require the existing role-based session (`viewer`, `operator` or `reviewer`).

## API and UI

- `GET /healthcare-simulator` — the light RAG simulator page, including the integrated patient-flow simulation section.
- `GET /api/healthcare-simulator` — default synthetic forecast, planning assumptions and optimiser availability.
- `POST /api/healthcare-simulator/optimize` — scenario evaluation, OR-Tools plan and bottleneck intelligence for a scenario configuration.
- `GET /api/healthcare-flow-simulation` — seeded synthetic discrete-event patient-flow simulation; see the [patient-flow guide](INFUSIONIQ_PATIENT_FLOW_SIMULATION.md).

## Important limitations

- All data is synthetic and deterministic. No facility systems or patient records are connected.
- The aggregate chair-hour calculator, optimiser and bottleneck intelligence do not model appointment-level schedules, chair compatibility, staff skill mix, medication preparation, breaks, chair turnover, or real staffing constraints. Section 06 adds a prototype discrete-event patient-flow view with simplified resource pools, but it is not a validated digital twin or facility-calibrated model.
- Rule-based option cards are simple scenario comparisons; the OR-Tools plan optimises the aggregate chair-hour model only.
- P50/P80/P95 quantiles are empirical synthetic residual quantiles, not calibrated real-world coverage guarantees.
- Cost units are illustrative and deliberately not currency-denominated.

A facility pilot would require approved aggregate/de-identified operational history, facility-specific data mapping, chronological backtesting, quantile calibration, workflow validation, and security/privacy approval.
