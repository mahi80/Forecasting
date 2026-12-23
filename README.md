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

The default `main` branch retains the lightweight starter. The `enterprise-forecasting-upgrade` branch replaces the in-memory workflow with a PostgreSQL-checkpointed LangGraph workflow and adds future forecasts, model adapters, visualizations and experiment history. It remains a pre-production integration: test model runtimes, security, data leakage, backtesting, failure recovery and deployment topology in your environment.

Before production, add authentication/RBAC, durable job state, data leakage tests, walk-forward validation, future-covariate handling, model versioning, artifact storage, cancellation/retries and monitoring.


## Enterprise upgrade (feature branch)

The `enterprise-forecasting-upgrade` branch adds:

- LangGraph StateGraph with PostgreSQL `PostgresSaver` checkpoints and resumable `interrupt()` / `Command(resume=...)` human approvals.
- Chronos-2, TimesFM 3 and Moirai 2.0 adapter modules with explicit covariate capability boundaries.
- Plotly forecast and interval charts, SHAP / permutation feature explanation, experiment history and forecast CSV export.
- PostgreSQL Docker Compose service, environment template and workflow-resume test.

Install `requirements-enterprise.txt`, configure `CHECKPOINT_DATABASE_URL`, then run `uvicorn app.main:app --reload`. See [Enterprise upgrade guide](docs/ENTERPRISE_UPGRADE.md).

**Model constraints:** Chronos-2 and TimesFM 3 accept multivariate/covariate inputs. Moirai 2.0 adapter is univariate. TimesFM 3 self-hosted weights are non-commercial; use authorized Google Cloud inference for commercial workloads. The experiment UI now accepts an optional validated future-known covariate CSV; foundation models use expanding-window rolling-origin backtesting and empirical residual interval calibration.

This branch needs dependency and model smoke tests in your target environment before production rollout.


### Final pre-production work added

- Optional future-known covariate CSV upload, strict horizon/timestamp validation and adapter-specific covariate routing.
- Three expanding-window rolling-origin folds for Chronos-2, TimesFM 3 and Moirai 2.0; empirical residual calibration and interval coverage diagnostics.
- PostgreSQL checkpoint integration test plus opt-in CUDA/model-checkpoint smoke tests and GitHub Actions workflow (`.github/workflows/integration.yml`).

See [enterprise upgrade guide](docs/ENTERPRISE_UPGRADE.md). PostgreSQL CI can run on GitHub-hosted runners. GPU/model tests require a configured self-hosted runner with CUDA, model packages and downloaded checkpoints; they have not been executed in this environment.


## Production hardening

The `production-platform-hardening` branch adds a Redis/Celery durable queue, OIDC JWT authentication and role checks, cooperative cancellation, bounded retries, PostgreSQL-backed job status, S3-compatible artifact manifests with SHA-256, model provenance, Prometheus metrics, leakage tests and expanding-window walk-forward validation. Forecast adapters include SARIMAX, Prophet, Chronos-2, TimesFM 3, Moirai 2.0 and MOMENT; Mamba/Transformer checkpoints use a documented custom adapter contract. See [production hardening guide](docs/PRODUCTION_HARDENING.md) and run with `docker compose up --build` after copying `.env.example` to `.env`.



## InfusionIQ capacity simulator

The healthcare showcase includes a separate **Capacity simulator** tab at `/healthcare-simulator`. It demonstrates synthetic P50/P80/P95 demand scenarios, chair-hour capacity calculations, and what-if controls for chairs, operating hours, demand and occupancy duration. All outputs are illustrative synthetic estimates; see [the simulator methodology and limitations](docs/INFUSIONIQ_CAPACITY_SIMULATOR.md).

## Healthcare capacity intelligence demo

The `production-platform-hardening` branch includes a healthcare operations showcase using reproducible synthetic infusion-centre data, plus an interactive capacity command centre. It demonstrates facility-level forecasting for scheduled demand, attended visits and chair-hour utilization, with a chronological holdout benchmark and exported forecasts.

Quick start:

```bash
python demos/healthcare/generate_synthetic_data.py --output data/healthcare_demo.csv
python demos/healthcare/run_demo.py --input data/healthcare_demo.csv --output-dir artifacts/healthcare_demo
```

Run the FastAPI application and open `/healthcare-demo` for the interactive command centre. See [Healthcare demo guide](demos/healthcare/README.md) and [technical architecture / pilot brief](docs/HEALTHCARE_CAPACITY_INTELLIGENCE.md).

**Scope:** synthetic operational data only. This is a technical showcase, not a clinically validated product, patient-level no-show model or production healthcare deployment. Customer evaluation requires approved aggregate/de-identified data, rolling-origin validation, security and governance review.


## InfusionIQ product walkthrough

A 66-second widescreen walkthrough of the healthcare capacity command centre, with open-source Piper narration and a restrained ambient soundtrack. The walkthrough uses synthetic demonstration data; it does not represent live clinical data or validated clinical predictions.

[Watch the InfusionIQ product walkthrough](https://d2ol7oe51mr4n9.cloudfront.net/user_3LE3jxWnEFeOP4lXHceMtXtCgn7/03cf3d32-1309-4780-9e82-116f9bbc5eea.mp4).

