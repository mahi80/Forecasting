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


## Production platform branch

The `production-platform` branch replaces the local thread pool with a Redis-backed Celery queue and independent workers, while PostgreSQL stores durable LangGraph checkpoints and experiment/job state. It adds JWT role checks, cooperative cancellation, bounded retries, model configuration hashes, S3-compatible artifact persistence, temporal leakage tests, walk-forward validation and a Prometheus endpoint.

### Run the stack

```bash
cp .env.example .env
# Replace sample passwords/secrets and configure an S3-compatible ARTIFACT_BUCKET.
docker compose up --build -d
```

See [production readiness and release gates](docs/PRODUCTION_READINESS.md).

### UX walkthrough video

A GitHub Actions workflow renders and commits a short playable MP4 walkthrough to [docs/forecasting-platform-demo.mp4](docs/forecasting-platform-demo.mp4) after this branch is merged to `main`. It covers upload/configuration, approvals, durable execution, model comparison, forecast visualization and operations. The generated video is illustrative UX; it is not a recording of a live production deployment.
