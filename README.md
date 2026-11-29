# Multivariate Forecasting Workbench

A FastAPI + HTMX starter for guided multivariate time-series experiments. Upload a CSV, choose a timestamp, target and independent variables, inspect stationarity diagnostics, and approve workflow stages in the browser.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000.

## Included

- CSV upload and column selection
- ADF and KPSS stationarity diagnostics
- Time-index alignment and missing-value handling
- HTMX-based upload/configuration UI
- Backend worker execution and progress status
- Human approval checkpoints
- Gradient-boosting adapters: Histogram Gradient Boosting, CatBoost, XGBoost and LightGBM
- Basic holdout metrics: MAE, RMSE and MAPE

## Important scope notes

This repository contains a starter implementation, not a production-ready forecasting platform. The current workflow uses in-memory job state and a local thread pool; use a durable queue and persistent checkpoint store for deployment. The current model runners produce a holdout leaderboard; future-horizon forecast generation, SARIMAX/Prophet and foundation-model adapters (TimesFM, Chronos-2, Moirai, MOMENT, Mamba and Transformers) remain planned extensions. Stationarity tests are diagnostic; tree-based models do not require stationary inputs.

Before production, add authentication/RBAC, durable job state, data leakage tests, walk-forward validation, future-covariate handling, model versioning, artifact storage, cancellation/retries and monitoring.
