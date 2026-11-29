# Enterprise upgrade

## LangGraph + PostgreSQL

`app/enterprise_graph.py` defines a real StateGraph: profile → data-review approval → preprocess → training approval → train → champion approval → persist. Approval nodes call `interrupt()`; FastAPI resumes the same thread using `Command(resume=...)`. PostgreSQL `PostgresSaver` is used with `.setup()`; the app refuses to fall back to in-memory checkpoints. Configure `CHECKPOINT_DATABASE_URL`. Set `EXPERIMENT_DATABASE_URL` to PostgreSQL for production history (SQLite is only the local default).

## Model adapters

- Chronos-2: `Chronos2Pipeline.predict_df`; selected X columns are passed as past-only covariates; native 0.1/0.5/0.9 quantiles form the interval.
- TimesFM 3: evaluator API with multivariate target tensor and past-only covariate channels. Self-hosted 3.0 weights are non-commercial only; use authorized Google Cloud services for commercial workloads under their terms.
- Moirai 2.0: deliberately univariate adapter; it does not accept the selected X covariates. Use Chronos-2 or TimesFM 3 for covariate-conditioned forecasting.
- Tree models use lag/rolling/calendar features and chronological holdout residual bands.

Selected X columns are historical covariates. This version does not invent future driver values. A separate future-covariate upload/validation flow is still needed for known-future scenario forecasting.

## Charts, intervals, SHAP, history

Plotly displays history, forecast and intervals. Chronos-2/TimesFM 3/Moirai use native quantiles or predictive samples. Tree-model bands use empirical holdout residual quantiles and must be coverage-backtested before decision use. SHAP TreeExplainer is attempted for tree models, with permutation importance fallback. Experiment history uses SQLAlchemy.

## Run

```bash
docker compose up -d postgres
pip install -r requirements-enterprise.txt
# Export CHECKPOINT_DATABASE_URL and optionally EXPERIMENT_DATABASE_URL
uvicorn app.main:app --reload
```

Install model packages on isolated inference workers. Chronos-2: `pip install chronos-forecasting`. Moirai: Salesforce uni2ts from its official repo. TimesFM 3: follow the Google repo's supported backend instructions and license.
