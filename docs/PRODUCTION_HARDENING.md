# Production hardening and deployment

This branch layers operational controls onto the forecasting workbench. It is a production-oriented reference implementation, not a claim that a particular cloud deployment has been security-reviewed or load-tested.

## Architecture

- FastAPI/HTMX web tier: CSV upload, configuration, review/approval, forecast visualizations and experiment history.
- Forecast adapters: tree ensembles, SARIMAX, Prophet, Chronos-2, TimesFM 3, Moirai 2.0 and MOMENT. Mamba and generic Transformer checkpoints are loaded through the documented custom-adapter callable contract because their time-series APIs and covariate layouts are checkpoint-specific.
- Celery workers + Redis: durable asynchronous queue, late acknowledgement, worker-loss redelivery, prefetch=1 and bounded exponential retries.
- LangGraph + PostgreSQL: durable graph checkpoints and resumable human approvals on stable `thread_id` values.
- SQLAlchemy experiment store: durable job status and metadata. Set `EXPERIMENT_DATABASE_URL` to PostgreSQL in production.
- Artifact store: S3-compatible object storage when `ARTIFACT_BUCKET` is configured; local disk is development-only. Source CSV, prepared dataset and forecast result manifests include SHA-256 and model version.
- Monitoring: Prometheus counters/histograms at `/metrics`, structured Python logging and `/health`.

## Authentication and RBAC

Configure `OIDC_ISSUER`, `OIDC_AUDIENCE`, and `OIDC_JWKS_URL`. The API validates signed RS256/ES256 JWTs, issuer, audience and signature; the token must contain roles/groups:
- `viewer`: dashboard, job details, history and approved forecast download.
- `operator`: upload, create and cancel jobs.
- `reviewer`: approve/reject LangGraph checkpoints.
- `monitor`: Prometheus metrics.
- `admin`: all roles.

The browser can send the access token as a bearer token or secure `access_token` cookie. Integrate the cookie with your organization's OIDC login gateway; this repository validates tokens but does not implement an identity-provider login/consent screen. Set `AUTH_DISABLED=false` in production. The development Compose file sets it true only for local use. Put TLS, secure cookie flags, CSRF protection for cookie-authenticated forms, rate limiting and upload malware scanning at the ingress/application boundary before exposing the service.

## Durable queue, retries and cancellation

Run the API and Celery worker as separate processes. Redis is the broker; PostgreSQL remains the authoritative LangGraph checkpoint store. Celery uses late acknowledgements, rejects tasks on worker loss, prefetches one task and retries transient task exceptions up to three times with exponential backoff. Job state and progress are persisted in the experiment store.

Cancellation writes a persistent cancellation state and revokes a queued task. Running workflows check the cancellation flag between graph stages. A long-running native model call may not stop immediately; use worker time limits and model-specific cooperative cancellation if required by your SLA. Do not use forceful worker termination as the normal cancellation mechanism.

## Leakage-safe validation

Tree model features use lagged target values and shifted rolling statistics. The model selector also includes SARIMAX and Prophet with optional known-future exogenous covariates. MOMENT is target-only in this adapter; Moirai 2.0 is univariate. The test suite asserts that perturbing a future target does not alter earlier feature rows.

Every adapter is ranked on one shared protocol: expanding-window rolling-origin h-step-ahead backtests (three origins by default). Tree models recursively forecast h steps and retrain per origin, matching the foundation/statistical adapters; one-step walk-forward metrics are retained as diagnostics only and are never mixed into champion selection. Backtest folds carry the last observed X forward from each origin (the same assumption as the production path without a known-future CSV), so validation never peeks at realized future covariates. Forecast bands are calibrated with pooled rolling-origin residual quantiles, while reported coverage is scored leave-one-origin-out (residuals used to fit the quantiles never score the same origin), so coverage is out-of-sample. Empirical residual offsets are still not a formal coverage guarantee; review per-horizon coverage, seasonality/regime drift and business-specific asymmetric loss and use conformal calibration where appropriate. ADF/KPSS outputs are diagnostics only; tree models do not require stationary inputs.

## Model and artifact versioning

Every result stores model name, configured version, checkpoint identifier, Python/package versions, Git commit and inference configuration. Set `MODEL_VERSION` and `GIT_COMMIT` in deployment. MOMENT uses `MOMENT_CHECKPOINT`; Mamba/Transformer plugins are configured by JSON `FORECAST_CUSTOM_ADAPTERS`, mapping `mamba` and/or `transformer` to `python.module:function` callables. Each callable receives `(frame, target, xcols, horizon, future_covariates=...)` and must return a numeric `forecast` plus optional `lower`/`upper` arrays. Use immutable model/checkpoint identifiers and never silently update a model alias in a reproducible production experiment. Source data, prepared data and forecast results are stored with SHA-256 manifests. For production, set an S3-compatible `ARTIFACT_BUCKET`, IAM workload identity and bucket encryption/versioning/retention; local artifact storage is disabled when `ENVIRONMENT=production`.

## Deploy locally

```bash
cp .env.example .env
# For local demo only: AUTH_DISABLED=true
docker compose up --build
```

Open http://localhost:8000. Compose starts PostgreSQL, Redis, the API and a Celery worker. For a production deployment, set `ENVIRONMENT=production`, `AUTH_DISABLED=false`, OIDC values, PostgreSQL/Redis credentials, S3 bucket and secrets from your secret manager. Do not use the example passwords.

## Tests

```bash
pip install -r requirements-enterprise.txt pytest
# For MOMENT, install the optional momentfm extra; for Mamba/Transformer install the exact checkpoint-compatible runtime.
pytest -q tests/test_data_leakage_walkforward.py tests/test_queue_config.py tests/test_enterprise_graph.py
```

PostgreSQL checkpoint tests and CUDA/model checkpoint tests are separately gated in `.github/workflows/integration.yml`. They require real PostgreSQL and a configured GPU runner with model dependencies/checkpoints. Do not treat a passing unit test as proof of GPU, throughput, disaster recovery, authorization integration or production SLA.

## Remaining deployment gates

1. Execute PostgreSQL persistence/restart and Celery worker-kill/re-delivery tests in the target environment.
2. Run GPU checkpoint smoke tests for every enabled model adapter; confirm model licenses, checkpoint hashes and provider terms.
3. Complete OIDC end-to-end tests for all roles, cookie CSRF, secure cookie settings, token rotation and audit log retention.
4. Add object-store lifecycle, encryption/KMS, restore tests and private network policies.
5. Load-test uploads, queue concurrency, checkpoint throughput, cancellation latency and p95/p99 forecast duration.
6. Add alert thresholds, traces/correlation IDs, drift monitoring, forecast-quality monitoring and on-call runbooks.
7. Pin all dependencies, container image digests and model checkpoint revisions; scan SBOM and container vulnerabilities.
