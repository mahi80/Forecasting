# Production deployment hardening

## Runtime topology
- FastAPI web/API replicas behind ingress and enterprise OIDC proxy.
- Redis 7 with AOF persistence as Celery broker/result backend.
- Independent Celery workers; isolate GPU worker queue and scale by queue depth.
- PostgreSQL for LangGraph PostgresSaver checkpoints and experiment/job records.
- S3-compatible object storage for source, prepared, future-covariate and model-result artifacts.
- Prometheus metrics endpoint and centralized structured logs.

## Configuration
Copy `.env.example` to `.env` for local Compose. Set `CHECKPOINT_DATABASE_URL`, `EXPERIMENT_DATABASE_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `AUTH_JWT_SECRET`, `AUTH_JWT_ISSUER`, `AUTH_JWT_AUDIENCE`, and `ARTIFACT_BUCKET` for production. Keep secrets in a secret manager. Never use the local sample password or shared HS256 secret in production.

## Authentication and authorization
API routes require a signed JWT bearer token. Roles: `forecaster` submits and reads work; `reviewer` approves/rejects; `admin` can cancel/retry and inspect experiment history. The sample verifier uses HS256 for local integration. Production SSO must replace it with OIDC/JWKS RS256 or ES256 verification, key rotation and claims validation. Tenant-level row/object isolation is not implemented; enforce tenant_id in every DB and artifact access before multi-tenant deployment. Configure ingress/SSO to inject bearer tokens for browser UI access.

## Durable jobs, checkpoints and cancellation
Celery uses Redis, late acknowledgements, worker-lost requeue, timeouts and bounded retries. LangGraph state is checkpointed in PostgreSQL and resumes approval interrupts by thread_id. Experiment rows preserve queue state, Celery task ID, retry attempt and cancellation request. Cancellation is cooperative between graph stages and between model runs; it does not forcibly interrupt a currently executing GPU kernel.

## Model governance and validation
- Expanding-window rolling-origin validation is used for tree and foundation adapters.
- Temporal leakage tests ensure target lags and rolling windows only use past observations.
- Model config hashes and code revision are stored in experiment metadata.
- Source, prepared, future-covariate and model-result artifacts are persisted through the S3-compatible adapter.
- Intervals are empirical; monitor coverage by horizon/segment and recalibrate based on realized outcomes.
- Pin model packages and immutable checkpoint revisions for release. Foundation-model tests require actual CUDA hardware and downloaded checkpoints.

## Deployment
```bash
cp .env.example .env
# Replace every sample secret/password; configure ARTIFACT_BUCKET and JWT settings.
docker compose up --build -d
```
API: http://localhost:8000. Health: `/health`. Prometheus scrape: `/metrics`. Worker inspection: `celery -A app.queue.celery_app inspect active`.

## Release gates
1. Deploy HA PostgreSQL with backups/PITR and HA Redis with durable storage.
2. Replace sample HS256 validation with organization OIDC/JWKS integration.
3. Add tenant isolation, ingress TLS, CSRF protections for cookie-based browser sessions, rate limits and malware scanning for uploads.
4. Run PostgreSQL restart/resume, Redis broker restart, retries, cancellation, temporal leakage and walk-forward tests.
5. Run model checkpoint smoke tests on actual target CUDA hardware.
6. Validate artifact encryption/versioning/retention, audit logging, access controls, disaster recovery and rollback.
7. Monitor queue age/depth, worker retries, checkpoint errors, forecast latency, interval coverage and realized forecast error.
