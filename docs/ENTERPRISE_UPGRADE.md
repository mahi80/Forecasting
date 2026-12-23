# Enterprise upgrade

## LangGraph + PostgreSQL

`app/enterprise_graph.py` defines a StateGraph: profile → data-review approval → preprocess → training approval → train → champion approval → persist. Approval nodes call `interrupt()`; FastAPI resumes the same `thread_id` using `Command(resume=...)`. PostgreSQL `PostgresSaver` is used with `.setup()`; no in-memory production fallback exists. Configure `CHECKPOINT_DATABASE_URL`. Set `EXPERIMENT_DATABASE_URL` to PostgreSQL for production experiment history (SQLite is local development only).

## Known-future covariate upload

The experiment form accepts an optional second CSV containing the timestamp and all selected X columns. It must contain exactly one complete row per requested horizon timestamp, with unique, numeric, non-null values. The backend validates the timestamp sequence and stores the validated file with the experiment. Tree models use the supplied X value at each forecast step; Chronos-2 receives the future rows with a missing target; TimesFM-3 receives past and future covariate channels. Moirai 2.0 remains univariate and intentionally does not use X. Without a future covariate file, tree models carry forward the last observed X value and record that assumption in the result.

## Rolling-origin validation and interval calibration

All adapters (tree models, SARIMAX, Prophet and the foundation models) are evaluated on three expanding-window rolling-origin h-step origins by default on the same protocol. Metrics include MAE/RMSE, base interval coverage, and empirical 10th/90th residual offsets. Final forecast bands are shifted using the pooled rolling-origin residual quantiles, while the reported calibrated coverage is computed leave-one-origin-out so calibration residuals never score the same intervals. Backtest folds carry forward the last observed X from each origin instead of peeking at realized future covariates. This is empirical calibration, not a guarantee of nominal coverage; increase the number of origins and use conformal methods / coverage tests appropriate to the business loss before production.

## Model adapters

- Chronos-2: long-format `predict_df` input; historical and future covariates are included.
- TimesFM 3: evaluator adapter; self-hosted 3.0 weights are non-commercial only. An explicit acknowledgement flag is required for local non-commercial evaluation; commercial use must go through an authorized Google Cloud service and applicable terms.
- Moirai 2.0: univariate quantile adapter; X variables are not passed to it.
- Temporal Fusion Transformer (TFT): optional `pytorch-forecasting` / Lightning / PyTorch adapter; not installed by the trimmed Render requirements. Uses uploaded or carried-forward X columns plus calendar features as known-future reals, returns native 10th/50th/90th quantile heads, and is calibrated on the shared rolling-origin protocol. Tune with `TFT_ACCELERATOR`, `TFT_MAX_EPOCHS` (15), `TFT_MAX_ENCODER_LENGTH` (60), `TFT_BATCH_SIZE` (64), `TFT_LEARNING_RATE` (0.03), `TFT_HIDDEN_SIZE` (16), `TFT_ATTENTION_HEADS` (2), `TFT_HIDDEN_CONTINUOUS_SIZE` (8) and optional `TFT_LIMIT_TRAIN_BATCHES` (0).

## Charts, SHAP and history

Plotly displays history, forecast and intervals. Tree-model intervals use chronological residuals. SHAP TreeExplainer is attempted for tree models, with permutation importance fallback. Experiment history uses SQLAlchemy.

## Integration testing

Fast tests: `pytest -q tests/test_future_covariates.py tests/test_rolling_backtest.py tests/test_enterprise_graph.py`.

PostgreSQL: start `docker compose up -d postgres`, set `CHECKPOINT_DATABASE_URL=postgresql://forecast:change-me@localhost:5432/forecasting`, set `RUN_POSTGRES_INTEGRATION=1`, then run `pytest -q tests/integration/test_postgres_checkpoint.py`.

GPU/checkpoint smoke tests: use a CUDA runner with Chronos-2, TimesFM 3 and Salesforce uni2ts/Moirai dependencies and checkpoint access installed; set `RUN_MODEL_INTEGRATION=1`, `FORECAST_DEVICE=cuda`, and (only for eligible non-commercial TimesFM weights) `TIMESFM3_NONCOMMERCIAL_ACK=true`, then run `pytest -q tests/integration/test_model_checkpoints.py`. The GitHub Actions workflow includes a PostgreSQL service job and an opt-in self-hosted GPU job. A green PostgreSQL job does not substitute for the GPU job.

## Run app

```bash
docker compose up -d postgres
pip install -r requirements-enterprise.txt
# Export CHECKPOINT_DATABASE_URL and EXPERIMENT_DATABASE_URL
uvicorn app.main:app --reload
```
