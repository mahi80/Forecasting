# InfusionIQ Capacity Simulator

## What it demonstrates

The simulator is a separate tab within the InfusionIQ healthcare demonstration. It lets an operator change assumed chair count, additional operating hours, demand uplift/reduction, and average chair occupancy duration. It recalculates daily chair-hour demand under P50, P80, and P95 demand quantiles and compares the scenario with a synthetic baseline.

## Forecast method

The API generates the same deterministic 900-day synthetic infusion operations series used by the healthcare showcase. It shifts the synthetic dates to end on the previous UTC day so the demonstration timeline remains current-looking.

The reference forecast uses the average of up to four recent observations for the same weekday. Quantile offsets are empirical quantiles (50th, 80th, 95th) of one-week-ahead attended-visit residuals from the last 180 synthetic observations:

- residual = observed attended visits − attended visits seven days earlier
- quantile demand = max(0, weekday reference + empirical residual quantile)

These are demonstration quantiles calibrated on synthetic residuals. They are not facility-specific calibrated prediction intervals and are not a production model.

## Capacity calculations

For each forecast day and scenario:

- demand chair-hours = demand quantile × scenario demand multiplier × scenario average occupancy duration
- available chair-hours = scenario chair count × (synthetic weekday operating hours + scenario additional hours)
- utilisation = demand chair-hours / available chair-hours × 100
- P80 capacity gap = max(0, P80 demand chair-hours − available chair-hours), summed over the 14-day horizon
- P95 pressure day = a day with P95 utilisation greater than 90%

The baseline uses the median staffed-chair count and median occupancy duration from the latest 28 synthetic days, with no demand uplift or additional hours.

## Important limitations

- All data is synthetic and deterministic. No facility systems or patient records are connected.
- The simulator is an aggregate chair-hour calculator, not a discrete-event patient-flow simulation.
- It does not model appointment-level schedules, chair compatibility, staff skill mix, medication preparation, breaks, chair turnover, or real staffing constraints.
- The option cards are simple rule-based scenario comparisons, not an optimisation solver.
- Scenario outputs are illustrative planning estimates, not clinical predictions, operational guarantees, or validated recommendations.
- P50/P80/P95 quantiles are empirical synthetic residual quantiles, not guarantees or calibrated real-world coverage levels.

A facility pilot would require approved aggregate operational history, facility-specific data mapping, chronological backtesting, quantile calibration, workflow validation, and security/privacy approval.
