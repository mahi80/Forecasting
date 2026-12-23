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


## Healthcare capacity intelligence demo

This branch includes a healthcare operations showcase using reproducible synthetic infusion-centre data, plus an interactive capacity command centre. It demonstrates facility-level forecasting for scheduled demand, attended visits, cancellations and chair-hour utilization, with recursive HistGradientBoosting forecasts, 80% prediction intervals, capacity-gap and operational risk signals, a chronological holdout benchmark against a seasonal-naive baseline, methodology/leakage disclosures and exported forecasts.

Quick start:

```bash
python demos/healthcare/generate_synthetic_data.py --output data/healthcare_demo.csv
python demos/healthcare/run_demo.py --input data/healthcare_demo.csv --output-dir artifacts/healthcare_demo
```

Run the FastAPI application and open `/healthcare-demo` for the interactive command centre and `/healthcare-simulator` for the what-if capacity lab. The simulator adds P50/P80/P95 scenario modelling, Google OR-Tools CP-SAT capacity optimisation (installed from `requirements.txt` and the trimmed Render requirements), RAG-ranked bottleneck intelligence, an integrated synthetic patient-flow discrete-event simulation (synthetic arrival waves, short/standard/extended treatment-complexity mix, illustrative cancellation/no-show rates, stage queues, time in centre and simulation-interval ranges), an operational resource-twin snapshot, and a protected decision-intelligence API (`GET /api/healthcare-decision-intelligence`) that scores bounded resource mixes under a daily budget with an OR-Tools/fallback solver and illustrative USD economics. See [Capacity simulator guide](docs/INFUSIONIQ_CAPACITY_SIMULATOR.md), [Patient-flow simulation guide](docs/INFUSIONIQ_PATIENT_FLOW_SIMULATION.md), [Operations twin guide](docs/INFUSIONIQ_OPERATIONS_TWIN.md), [CTO decision intelligence guide](docs/INFUSIONIQ_CTO_DECISION_INTELLIGENCE.md), [Healthcare demo guide](demos/healthcare/README.md) and [technical architecture / pilot brief](docs/HEALTHCARE_CAPACITY_INTELLIGENCE.md).

**Scope:** synthetic operational data only. This is a technical showcase, not a clinically validated product, patient-level no-show model or production healthcare deployment. Customer evaluation requires approved aggregate/de-identified data, rolling-origin validation, security and governance review.

### Forecasting adapters

The workbench offers every adapter whose optional packages are installed in the deployment, including Gradient Boosting, SARIMAX, Prophet, Chronos-2, TimesFM 3, Moirai 2.0, MOMENT and a Temporal Fusion Transformer (TFT) adapter. The TFT adapter uses `pytorch-forecasting` plus Lightning/PyTorch, is listed in `requirements-enterprise.txt`, and is intentionally omitted from the trimmed Render runtime (`requirements-render.txt`).


## Landing page and free Render showcase

`/` serves a dark-themed landing page with the walkthrough video beside the hero copy and direct links to each live demo:

- **Forecasting Workbench** — `/workbench` (one-click live sample forecast or CSV upload, diagnostics, h-step rolling-origin backtests, resumable approvals, forecast chart and CSV export; only model adapters whose packages are installed in the deployment are offered)
- **Healthcare Command Centre** — `/healthcare-demo` (eye-friendly light-grey command centre with RAG status colours: 7/14-day demand forecast and 80% intervals, chair-capacity outlook, operational risk panel, model comparison and methodology disclosure; clickable charts/KPIs/risk rows drill down to the raw synthetic rows with search, pagination and CSV export; connector architecture section with FHIR R4 and HL7 v2 sandbox mappers, six integration protocols, five priority pilot systems and a source-system integration matrix)
- **Capacity Simulator** — `/healthcare-simulator` (light RAG what-if lab with live P50/P80/P95 chair-hour scenarios, baseline comparison, OR-Tools CP-SAT capacity plan, bottleneck intelligence, an integrated seeded patient-flow discrete-event simulation with sample synthetic journeys, resource-twin snapshot and decision-intelligence copilot, and explicit model limitations; also linked from the command centre sidebar)

The hero walkthrough video is the externally hosted narrated film (linked from PR #8, not stored as a Git binary). Override it with the `LANDING_VIDEO` environment variable (any direct MP4/WebM URL), or drop a video into `docs/assets/` (a file containing `landing` in its name is preferred).

Deploy the whole showcase as one free Render web service with the included Blueprint:

1. Push this branch (or merge it into `main`) and open Render → **New → Blueprint**, pointing at the repository. `render.yaml` creates one free Python web service from `requirements-render.txt` (trimmed: no torch/foundation-model packages).
2. The Blueprint sets `SIMPLE_AUTH=true` with demo credentials `test` / `test`, `SESSION_SECRET` generated by Render, `INLINE_JOBS=true`, `CHECKPOINT_SQLITE_PATH=data/checkpoints.sqlite` and `EXPERIMENT_DATABASE_URL=sqlite:///./data/experiments.db` in `render.yaml`. This is a **single-process showcase mode**: jobs run inline in the web request with a SQLite LangGraph checkpoint file, so no Redis, worker or PostgreSQL is needed. It is demo-only and is not a substitute for the production topology in [docs/PRODUCTION_HARDENING.md](docs/PRODUCTION_HARDENING.md).
3. Free instances have ephemeral disk and spin down when idle, so experiment history and checkpoints reset on redeploy/restart and the first request after idle is slow.
4. Sign-in is a simple cookie session (no Google/OIDC): unauthenticated visitors are redirected to `/login`, and signing in with username `test` and password `test` returns to the main landing page `/`. Set `SIMPLE_AUTH_USERNAME` / `SIMPLE_AUTH_PASSWORD` and `SESSION_SECRET` to change the demo credentials or session signing key. Do not put real data on the public instance. For a private deployment, set `SIMPLE_AUTH=false` and `AUTH_DISABLED=false`, configure `OIDC_ISSUER`/`OIDC_AUDIENCE`/`OIDC_JWKS_URL`, PostgreSQL and Redis, and set `INLINE_JOBS=false` with a separate Celery worker.

### Maya, the mock assistant

The landing page (and each full-screen demo) includes **Maya**, an animated smiley avatar assistant. She answers questions about the forecast workbench and healthcare demo, gives a mock "what's going on" assessment, and simulates sending reminders with Chat, Email and Microsoft Teams icons. These actions are **mock only** — no messages are actually sent and no external services are called.

## Product walkthrough video

The narrated 66-second InfusionIQ walkthrough (synthetic-data and forecast-baseline disclosures included) is hosted externally and linked from PR #8:

<video src="https://d2ol7oe51mr4n9.cloudfront.net/user_3LE3jxWnEFeOP4lXHceMtXtCgn7/03cf3d32-1309-4780-9e82-116f9bbc5eea.mp4" controls width="100%"></video>

[▶ Watch InfusionIQ — Product Walkthrough](https://d2ol7oe51mr4n9.cloudfront.net/user_3LE3jxWnEFeOP4lXHceMtXtCgn7/03cf3d32-1309-4780-9e82-116f9bbc5eea.mp4).

The earlier forecasting workbench UX clip is generated and committed as a playable MP4 by GitHub Actions after this change is merged to `main`.

<video src="https://github.com/mahi80/Forecasting/raw/refs/heads/main/docs/assets/forecasting-workbench-demo.mp4" controls width="100%"></video>

[Open or play the forecasting workbench MP4](https://github.com/mahi80/Forecasting/raw/refs/heads/main/docs/assets/forecasting-workbench-demo.mp4).
