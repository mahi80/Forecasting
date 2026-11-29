# Production deployment hardening

## Deployment topology
- FastAPI web/API replicas behind an ingress; OIDC identity provider issues JWT access tokens.
- Redis is the Celery broker/result backend. Run independent Celery workers (CPU and GPU queues can be separated by routing).
- PostgreSQL stores LangGraph checkpoints and durable experiment/job records.
- S3-compatible object storage stores uploaded data, preprocessed datasets, forecasts and model artifacts. Enable encryption, versioning, lifecycle retention and least-privilege IAM.
- Prometheus scrapes /metrics; ship structured logs/traces to the organization's observability stack.

## Required environment
`CHECKPOINT_DATABASE_URL`, `EXPERIMENT_DATABASE_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `AUTH_JWT_SECRET`, `AUTH_JWT_ISSUER`, `AUTH_JWT_AUDIENCE`, `ARTIFACT_BUCKET`. Configure an OIDC issuer/audience and key rotation in production; the HS256 example should be replaced with JWKS-based RS256/ES256 verification for enterprise SSO.

## Security/RBAC
API routes require a signed bearer JWT. Roles: `forecaster` can submit/read own work; `reviewer` can approve/reject HITL stages; `admin` can cancel/retry jobs and inspect all experiments. This baseline does not yet implement tenant row-level isolation; enforce tenant_id predicates and object-level ACLs before multi-tenant rollout. Do not expose raw filesystem paths to clients.

## Durable jobs, retries and cancellation
Celery uses Redis with late acknowledgements, worker-lost requeue, bounded task timeouts and retries. PostgreSQL experiment rows track status, task ID, attempts and cancellation request. Cancellation is cooperative at stage boundaries; use Celery revoke/terminate only as an emergency control because hard termination can interrupt model/GPU cleanup. LangGraph state remains resumable from PostgreSQL checkpoints.

## Validation and model governance
- Time-ordered leakage tests assert lag-only target features.
- Rolling-origin evaluation is mandatory for candidate selection; do not select a champion from a single holdout.
- Store model config hash, model package/checkpoint ID, code revision, data fingerprint and metrics with each experiment. Pin model revisions; never rely on mutable `latest` tags.
- Persist source, prepared data, forecast, evaluation and explanation artifacts to versioned object storage.
- Prediction interval coverage is empirical; monitor calibration drift and retrain/recalibrate by policy.
- Foundation-model GPU integration tests must execute on a real CUDA runner with the exact pinned checkpoints.

## Operational controls
Expose readiness/liveness and Prometheus metrics. Alert on queue age/depth, worker failures/retries, checkpoint write errors, model latency, forecast errors and interval coverage. Add structured request/job correlation IDs and retention policies.

## Launch checklist
1. Configure OIDC/JWKS verification, TLS, secret manager and role mappings.
2. Deploy HA Redis and PostgreSQL with backups/PITR; configure S3 versioning/encryption.
3. Deploy API and Celery workers independently; autoscale GPU pool on queue depth.
4. Run PostgreSQL restart/resume, Redis broker restart, cancellation/retry, leakage and walk-forward suites.
5. Run GPU smoke tests and shadow forecasts against production-like datasets.
6. Validate authorization, tenant isolation, artifact ACLs, load, disaster recovery and rollback.
