# Healthcare Predictive Capacity Intelligence Demo

A reproducible, **synthetic-data-only** demonstration of forecasting operational demand and capacity in an infusion centre. It is designed as a technical showcase for healthcare operations teams, including organisations such as Wrapt Health.

This demo is a complementary operational-planning capability. It does **not** predict an individual patient's clinical outcome, replace a no-show risk model, or make clinical decisions.

## What it demonstrates

- Multivariate operational signals: scheduled appointments, attendance, cancellations, treatment mix, average infusion duration, staffed chairs and available chair-hours.
- Four forecast targets: scheduled appointments, attended visits, cancellations and chair-hours required.
- A chronological holdout evaluation with MAE, RMSE and WAPE, plus a seasonal-naive baseline comparison and empirical 80% interval coverage.
- A recursive HistGradientBoosting forecaster with lag, rolling-window and calendar features, lagged covariates and leakage controls.
- A future 14-day forecast with 80% prediction intervals, capacity gaps, utilisation and risk levels.
- Reproducible data generation; no real patient data or PHI is used.

## Quick start

From the repository root:

```bash
pip install -r requirements.txt
python demos/healthcare/generate_synthetic_data.py --output data/healthcare_demo.csv
python demos/healthcare/run_demo.py --input data/healthcare_demo.csv --output-dir artifacts/healthcare_demo
```

The generator creates 900 daily rows. The runner prints holdout metrics and writes:
- `artifacts/healthcare_demo/metrics.json`
- `artifacts/healthcare_demo/forecast.csv`

## Data contract

| Column | Meaning |
|---|---|
| date | Daily date |
| scheduled_appointments | Scheduled infusion appointments |
| attended_visits | Visits attended |
| cancellations | Same-day/late cancellations in the synthetic scenario |
| oncology_share | Share of scheduled visits in the oncology category |
| avg_duration_hours | Mean treatment duration in hours |
| staffed_chairs | Chairs staffed that day |
| available_chair_hours | Staffed chairs × operating hours |
| chair_hours_used | Attended visits × mean duration |
| day_of_week, is_holiday | Calendar signals |

All values are synthetic and generated from explicit assumptions. They are not representative of any named hospital or customer.

## Modeling design

The example trains separate HistGradientBoostingRegressor models for scheduled appointments, attended visits, cancellations and chair-hours used. Features include lags (1, 7, 14, 28), rolling means, day-of-week, month and lagged operational covariates; same-day operational measurements are excluded to avoid leakage. Evaluation uses the final 20% of the timeline as a chronological holdout, compares against a weekday seasonal-naive lag-7 baseline, and reports 80% interval coverage calibrated on the first half of the holdout and evaluated on the second half. The operational forecast refits on all history and recurses over the horizon, widening interval bands by sqrt(step).

For a production evaluation, add expanding-window / rolling-origin backtesting across multiple horizons, segment performance by facility and service line, and test for leakage and regime changes.

## Integration opportunity

A customer pilot could evaluate whether facility-level forecasts improve:
1. Chair and staffing planning.
2. Advance identification of capacity-constrained days.
3. Waitlist and rescheduling decisions when paired with an approved outreach workflow.

Required customer inputs should initially be aggregate, de-identified operational data. Define governance, retention, access controls and permitted use with the customer before any data transfer.

## Architecture fit with this repository

This demo is intentionally a small, independently runnable showcase. The wider workbench contains model adapters, future-known covariate handling, LangGraph approval checkpoints, experiment history and production-hardening components. Those capabilities must be integration-tested in the target deployment; this demo does not claim that this script is wired into the full web application.

## Limitations

- Synthetic data only; no clinical or operational efficacy claim.
- Single-series demonstration; multi-facility hierarchical forecasting is a next step.
- Prediction intervals are empirical 80% holdout-residual bands from synthetic data, not clinically validated uncertainty estimates.
- No patient-level features, identifiers or clinical recommendations.
- Not validated for clinical use, production deployment or regulatory compliance.


## Interactive command-centre experience

Run the full FastAPI application and open `/healthcare-demo` to explore the interactive capacity dashboard. The workbench home page links to it. The dashboard API builds a deterministic synthetic dataset once per application process and returns:
- Recent observed appointments, cancellations, staffing and chair-hour utilisation.
- A 7/14-day model-driven outlook with 80% prediction intervals for attended visits and chair-hours.
- Planned-capacity comparisons, utilisation percentages, capacity gaps and risk levels.
- An operational risk panel with flagged dates and suggested planning actions.
- Chronological holdout MAE, RMSE and WAPE metrics, a seasonal-naive comparison table, interval coverage and the full methodology/leakage-control disclosure.

The forecast is produced by recursive HistGradientBoosting models trained within the demo process. All dates and operational values are synthetic, and metrics are illustrative only. The first dashboard load trains the models and may take a few seconds.
