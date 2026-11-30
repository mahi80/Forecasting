# Multivariate Forecasting Workbench

<p align="center">
  <a href="https://cdn.jsdelivr.net/gh/mahi80/Forecasting@main/docs/assets/forecasting-workbench-demo.mp4">
    <img src="docs/assets/forecasting-workbench-preview.gif" alt="Forecasting Workbench walkthrough preview" width="100%">
  </a>
  <br>
  <a href="https://cdn.jsdelivr.net/gh/mahi80/Forecasting@main/docs/assets/forecasting-workbench-demo.mp4"><b>▶ Watch the 90-second narrated walkthrough (MP4 with voiceover)</b></a>
</p>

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
