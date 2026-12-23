"""Forecast adapters, quantile intervals, leakage-aware tree baselines and SHAP explanations."""
from __future__ import annotations
import os, json, uuid, importlib.util, warnings
from pathlib import Path
import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import adfuller,kpss
from sklearn.metrics import mean_absolute_error,mean_squared_error
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance

ARTIFACTS=Path("data/experiments"); ARTIFACTS.mkdir(parents=True,exist_ok=True)
QUANTILES=[0.1,0.5,0.9]

def _load(path,ts):
    df=pd.read_csv(path); df[ts]=pd.to_datetime(df[ts],errors="coerce")
    return df.dropna(subset=[ts]).sort_values(ts).drop_duplicates(ts).set_index(ts)

def profile_and_diagnose(path,ts,cols):
    df=_load(path,ts); diag={}
    for col in cols:
        s=pd.to_numeric(df[col],errors="coerce").dropna()
        item={"n":int(len(s)),"adf_p":None,"kpss_p":None,"note":"Insufficient observations"}
        if len(s)>20 and s.nunique()>1:
            try:item["adf_p"]=float(adfuller(s,autolag="AIC")[1])
            except Exception:pass
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore"); item["kpss_p"]=float(kpss(s,nlags="auto")[1])
            except Exception:pass
            item["note"]="Stationary evidence" if item["adf_p"] is not None and item["kpss_p"] is not None and item["adf_p"]<.05 and item["kpss_p"]>=.05 else "Review trend / differencing / structural breaks"
        diag[col]=item
    return {"rows":len(df),"columns":list(df.columns),"missing":df.isna().sum().astype(int).to_dict(),
            "start":str(df.index.min()),"end":str(df.index.max())},diag

def preprocess_dataset(path,ts,target,xcols,freq):
    df=_load(path,ts); cols=[target]+xcols
    missing=[c for c in cols if c not in df.columns]
    if missing: raise ValueError(f"Columns not found: {missing}")
    frame=df[cols].apply(pd.to_numeric,errors="coerce")
    if freq and freq!="infer": frame=frame.resample(freq).mean()
    frame=frame.interpolate(method="time",limit_direction="both").ffill().bfill().dropna()
    if len(frame)<50: raise ValueError("At least 50 usable observations are recommended.")
    out=ARTIFACTS/f"{uuid.uuid4().hex}_prepared.csv"; frame.to_csv(out,index_label="timestamp")
    return str(out)

def _features(frame,target,xcols):
    x=pd.DataFrame(index=frame.index)
    for lag in [1,2,3,7,14]: x[f"{target}_lag{lag}"]=frame[target].shift(lag)
    for c in xcols:
        x[f"{c}_now"]=frame[c]; x[f"{c}_lag1"]=frame[c].shift(1)
    x["rolling_mean_7"]=frame[target].shift(1).rolling(7).mean()
    x["rolling_std_7"]=frame[target].shift(1).rolling(7).std()
    x["dow"]=frame.index.dayofweek; x["month"]=frame.index.month
    x["target"]=frame[target]
    return x.dropna()

def _tree_model(name):
    if name=="catboost":
        from catboost import CatBoostRegressor
        return CatBoostRegressor(iterations=350,depth=6,learning_rate=.04,verbose=False,random_seed=42)
    if name=="xgboost":
        from xgboost import XGBRegressor
        return XGBRegressor(n_estimators=350,max_depth=5,learning_rate=.04,objective="reg:squarederror",random_state=42,n_jobs=4)
    if name=="lightgbm":
        from lightgbm import LGBMRegressor
        return LGBMRegressor(n_estimators=350,learning_rate=.04,verbosity=-1,random_state=42)
    return HistGradientBoostingRegressor(max_iter=250,learning_rate=.06,random_state=42)

def _carry_forward_frame(history,xcols,horizon):
    """Future covariate rows equal to the last observed X at the forecast origin."""
    if not xcols: return None
    last=history[xcols].astype(float).iloc[-1].to_dict()
    return pd.DataFrame([last]*int(horizon))

def _residual_calibration(groups):
    """Pooled residual offsets plus honest leave-one-origin-out interval coverage.

    Residual quantiles used to calibrate future forecast bands are pooled across
    origins. Coverage is scored on each origin's residuals against quantiles fit
    on the OTHER origins only, so the reported number is not circular.
    """
    actual=np.concatenate([np.asarray(g["actual"],dtype=float) for g in groups])
    predicted=np.concatenate([np.asarray(g["pred"],dtype=float) for g in groups])
    residual=actual-predicted
    qlo,qhi=np.quantile(residual,[.1,.9])
    calibrated_coverage=None
    if len(groups)>=2:
        hits=[]
        for i,group in enumerate(groups):
            others=np.concatenate([np.asarray(other["actual"],dtype=float)-np.asarray(other["pred"],dtype=float)
                                   for j,other in enumerate(groups) if j!=i])
            lo,hi=np.quantile(others,[.1,.9])
            a=np.asarray(group["actual"],dtype=float); p=np.asarray(group["pred"],dtype=float)
            hits.extend(((a>=p+lo)&(a<=p+hi)).astype(float).tolist())
        calibrated_coverage=float(np.mean(hits))
    base_coverage=None
    if all(g.get("base_lo") is not None and len(g["base_lo"])==len(g["actual"])
           and g.get("base_hi") is not None and len(g["base_hi"])==len(g["actual"]) for g in groups):
        a=np.concatenate([np.asarray(g["actual"],dtype=float) for g in groups])
        blo=np.concatenate([np.asarray(g["base_lo"],dtype=float) for g in groups])
        bhi=np.concatenate([np.asarray(g["base_hi"],dtype=float) for g in groups])
        base_coverage=float(np.mean((a>=blo)&(a<=bhi)))
    return {"actual":actual,"predicted":predicted,
            "mae":float(mean_absolute_error(actual,predicted)),
            "rmse":float(np.sqrt(mean_squared_error(actual,predicted))),
            "mape":float(np.mean(np.abs((actual-predicted)/np.maximum(np.abs(actual),1e-8)))*100),
            "residual_q10":float(qlo),"residual_q90":float(qhi),
            "base_interval_coverage":base_coverage,
            "calibrated_interval_coverage":calibrated_coverage}

def _walk_forward_window(frame,cut,horizon,xcols):
    """Frame up to cut+horizon with test-window X carried forward from the origin."""
    window=frame.iloc[:cut+horizon].copy()
    for c in xcols:
        window[c]=window[c].astype(float)
        window.iloc[cut:,window.columns.get_loc(c)]=float(frame[c].iloc[cut-1])
    return window

def walk_forward_tree_backtest(frame,target,xcols,model_name,horizon,folds=3):
    """Expanding-window one-step-ahead evaluation with carried-forward covariates.

    Test features use lagged target observations and the last observed X at each
    origin; realized future X values are never peeked. Interval coverage is
    leave-one-origin-out.
    """
    h=int(horizon); n=len(frame)
    count=min(int(folds),max(1,(n-30)//max(1,h)))
    origins=[n-h*(count-i) for i in range(count)]
    groups=[]
    for cut in origins:
        if cut<30 or cut+h>n: continue
        window=_walk_forward_window(frame,cut,h,xcols)
        z=_features(window,target,xcols)
        test_labels=window.index[cut:cut+h]
        test=z.loc[z.index.isin(test_labels)]
        train=z.loc[~z.index.isin(test_labels)]
        if train.empty or test.empty: continue
        estimator=_tree_model(model_name)
        estimator.fit(train.drop(columns="target"),train["target"])
        pred=estimator.predict(test.drop(columns="target"))
        groups.append({"origin":str(window.index[cut]),"actual":test["target"].astype(float).tolist(),
                       "pred":np.asarray(pred,dtype=float).tolist(),"base_lo":None,"base_hi":None})
    if not groups: raise ValueError("Insufficient rows for requested walk-forward folds.")
    stats=_residual_calibration(groups)
    return {"folds":len(groups),"observations":len(stats["actual"]),
            "mae":stats["mae"],"rmse":stats["rmse"],"mape":stats["mape"],
            "residual_q10":stats["residual_q10"],"residual_q90":stats["residual_q90"],
            "interval_coverage":stats["calibrated_interval_coverage"],
            "coverage_method":"leave-one-origin-out residual quantiles",
            "validation_method":"expanding-window one-step walk-forward (covariates carried forward)"}

def _recursive_tree_forecast(model,history,target,xcols,horizon,future_covariates=None):
    """Recursive multi-step forecast using the exact _features() layout."""
    hist=history[[target]+list(xcols)].copy()
    future=[]
    for step in range(int(horizon)):
        row={}
        for lag in [1,2,3,7,14]:
            row[f"{target}_lag{lag}"]=float(hist[target].iloc[-lag]) if len(hist)>=lag else float(hist[target].iloc[-1])
        for c in xcols:
            row[f"{c}_now"]=float(future_covariates.iloc[step][c]) if future_covariates is not None else float(hist[c].iloc[-1])
            row[f"{c}_lag1"]=float(hist[c].iloc[-1])
        row["rolling_mean_7"]=float(hist[target].tail(7).mean())
        row["rolling_std_7"]=float(hist[target].tail(7).std() or 0)
        nxt=hist.index[-1]+(hist.index[-1]-hist.index[-2])
        row["dow"]=nxt.dayofweek; row["month"]=nxt.month
        val=float(model.predict(pd.DataFrame([row]))[0]); future.append(val)
        new={c:(float(future_covariates.iloc[step][c]) if future_covariates is not None else float(hist[c].iloc[-1])) for c in xcols}
        new[target]=val
        hist.loc[nxt]=new
    return future

def rolling_origin_tree_backtest(frame,target,xcols,model_name,horizon,folds=3):
    """Expanding-window h-step recursive tree backtest on the shared protocol.

    Each origin retrains on history up to the cut and recursively forecasts h
    steps carrying X forward, matching the production forecast path and the
    multi-step protocol used for the non-tree adapters.
    """
    h=int(horizon); n=len(frame)
    count=min(int(folds),max(1,(n-30)//max(1,h)))
    origins=[n-h*(count-i) for i in range(count)]
    groups=[]
    for cut in origins:
        if cut<30 or cut+h>n: continue
        history=frame.iloc[:cut]
        truth=frame[target].iloc[cut:cut+h].to_numpy(dtype=float)
        if len(truth)!=h: continue
        z=_features(history,target,xcols)
        if len(z)<10: continue
        estimator=_tree_model(model_name)
        estimator.fit(z.drop(columns="target"),z["target"])
        pred=_recursive_tree_forecast(estimator,history,target,xcols,h,None)
        groups.append({"origin":str(history.index[-1]),"actual":truth.tolist(),
                       "pred":pred,"base_lo":None,"base_hi":None})
    if not groups: raise ValueError("Insufficient rows for requested rolling-origin folds.")
    stats=_residual_calibration(groups)
    return {"folds":len(groups),"observations":len(stats["actual"]),
            "mae":stats["mae"],"rmse":stats["rmse"],"mape":stats["mape"],
            "residual_q10":stats["residual_q10"],"residual_q90":stats["residual_q90"],
            "base_interval_coverage":None,
            "calibrated_interval_coverage":stats["calibrated_interval_coverage"],
            "coverage_method":"leave-one-origin-out residual quantiles",
            "covariate_assumption":"Backtest folds carry forward last observed X at each origin.",
            "validation_method":"expanding-window rolling-origin h-step recursive (covariates carried forward)"}

def _tree_forecast(frame,target,xcols,name,horizon,future_covariates=None):
    z=_features(frame,target,xcols); cut=int(len(z)*.8)
    tr,te=z.iloc[:cut],z.iloc[cut:]
    if len(te)<5: raise ValueError("Insufficient holdout rows for time-ordered evaluation.")
    model=_tree_model(name); model.fit(tr.drop(columns="target"),tr.target)
    pred=model.predict(te.drop(columns="target"))
    # Refit on all history after evaluating on the chronological holdout.
    model.fit(z.drop(columns="target"),z.target)
    future=_recursive_tree_forecast(model,frame,target,xcols,horizon,future_covariates)
    rolling_origin=rolling_origin_tree_backtest(frame,target,xcols,name,horizon,folds=3)
    walk_forward=walk_forward_tree_backtest(frame,target,xcols,name,horizon,folds=3)
    lower=(np.asarray(future)+rolling_origin["residual_q10"]).tolist()
    upper=(np.asarray(future)+rolling_origin["residual_q90"]).tolist()
    shap_values=[]
    try:
        import shap
        explainer=shap.TreeExplainer(model)
        vals=explainer.shap_values(te.drop(columns="target").tail(min(200,len(te))))
        shap_values=[{"feature":c,"mean_abs_shap":float(v)} for c,v in zip(te.drop(columns="target").columns,np.abs(vals).mean(axis=0))]
        shap_values.sort(key=lambda x:x["mean_abs_shap"],reverse=True)
    except Exception:
        try:
            pi=permutation_importance(model,te.drop(columns="target"),te.target,n_repeats=5,random_state=42)
            shap_values=[{"feature":c,"mean_abs_shap":float(v),"source":"permutation_fallback"} for c,v in zip(te.drop(columns="target").columns,pi.importances_mean)]
            shap_values.sort(key=lambda x:x["mean_abs_shap"],reverse=True)
        except Exception: pass
    return {"model":name,
            "mae":rolling_origin["mae"],"rmse":rolling_origin["rmse"],"mape":rolling_origin["mape"],
            "forecast":future,"lower":lower,"upper":upper,"explainability":shap_values,
            "validation_actual":te.target.tolist(),"validation_predicted":pred.tolist(),
            "validation_dates":[str(x) for x in te.index],
            "walk_forward":walk_forward,"rolling_origin":rolling_origin,
            "interval_method":"Rolling-origin h-step residual quantiles (empirical; leave-one-origin-out coverage reported).",
            "covariate_assumption":"Uploaded future-known X values are used at each forecast step; otherwise the last observed X value is carried forward. Backtest folds carry X forward from each origin."}

def _sarimax(frame,target,xcols,horizon,future_covariates=None):
    from statsmodels.tsa.statespace.sarimax import SARIMAX
    y=frame[target].astype(float)
    exog=frame[xcols].astype(float) if xcols else None
    model=SARIMAX(y,exog=exog,order=(1,1,1),seasonal_order=(0,0,0,0),enforce_stationarity=False,enforce_invertibility=False)
    fit=model.fit(disp=False)
    future_x=(future_covariates[xcols].astype(float) if future_covariates is not None else pd.DataFrame([frame[xcols].iloc[-1].to_dict()]*horizon)) if xcols else None
    fc=fit.get_forecast(steps=horizon,exog=future_x)
    ci=fc.conf_int(alpha=.2)
    return {"forecast":fc.predicted_mean.astype(float).tolist(),"lower":ci.iloc[:,0].astype(float).tolist(),"upper":ci.iloc[:,1].astype(float).tolist(),"mae":None,"rmse":None,"mape":None,"interval_method":"SARIMAX 80% confidence interval","covariate_assumption":"Uploaded future-known X or last observed X carried forward."}

def _prophet(frame,target,xcols,horizon,future_covariates=None):
    from prophet import Prophet
    train=frame.reset_index().rename(columns={frame.index.name or "index":"ds",target:"y"})
    if "ds" not in train.columns: train=train.rename(columns={train.columns[0]:"ds"})
    model=Prophet(interval_width=.8)
    for col in xcols: model.add_regressor(col)
    model.fit(train[["ds","y"]+xcols])
    freq=pd.infer_freq(frame.index)
    if not freq: raise ValueError("Prophet requires an inferable timestamp frequency.")
    future=pd.DataFrame({"ds":pd.date_range(frame.index[-1],periods=horizon+1,freq=freq)[1:]})
    if xcols:
        future_x=future_covariates[xcols].reset_index(drop=True) if future_covariates is not None else pd.DataFrame([frame[xcols].iloc[-1].to_dict()]*horizon)
        for col in xcols: future[col]=future_x[col].to_numpy()
    pred=model.predict(future)
    return {"forecast":pred["yhat"].astype(float).tolist(),"lower":pred["yhat_lower"].astype(float).tolist(),"upper":pred["yhat_upper"].astype(float).tolist(),"mae":None,"rmse":None,"mape":None,"interval_method":"Prophet 80% predictive interval","covariate_assumption":"Uploaded future-known X or last observed X carried forward."}

def _chronos2(frame,target,xcols,horizon,future_covariates=None):
    from chronos import Chronos2Pipeline
    device=os.getenv("FORECAST_DEVICE","cuda")
    pipe=Chronos2Pipeline.from_pretrained(os.getenv("CHRONOS2_CHECKPOINT","amazon/chronos-2"),device_map=device)
    df=frame.reset_index().rename(columns={frame.index.name or "index":"timestamp"})
    if "timestamp" not in df.columns: df=df.rename(columns={df.columns[0]:"timestamp"})
    df.insert(0,"item_id","series_1")
    future_df=None
    if future_covariates is not None:
        freq=pd.infer_freq(frame.index)
        if not freq: raise ValueError("Cannot infer timestamp frequency for Chronos-2 future covariates.")
        future_df=future_covariates.copy().reset_index().rename(columns={future_covariates.index.name or "index":"timestamp"})
        if "timestamp" not in future_df.columns: future_df=future_df.rename(columns={future_df.columns[0]:"timestamp"})
        future_df.insert(0,"item_id","series_1")
        future_df["timestamp"]=pd.date_range(frame.index[-1],periods=horizon+1,freq=freq)[1:]
    pred=pipe.predict_df(df,future_df=future_df,id_column="item_id",timestamp_column="timestamp",target=target,
                         prediction_length=horizon,quantile_levels=QUANTILES,freq=None)
    row=pred[pred["target_name"]==target] if "target_name" in pred.columns else pred
    return {"forecast":row["predictions"].astype(float).tolist(),
            "lower":row["0.1"].astype(float).tolist(),"upper":row["0.9"].astype(float).tolist(),
            "median":row["0.5"].astype(float).tolist(),
            "interval_method":"Chronos-2 native 10th/90th quantiles",
            "covariate_assumption":"Chronos-2 receives historical X columns as past covariates and optional future_df as known-future covariates."}

def _timesfm3(frame,target,xcols,horizon,future_covariates=None):
    if os.getenv("TIMESFM3_NONCOMMERCIAL_ACK", "").lower() not in ("1", "true", "yes"):
        raise RuntimeError("TimesFM 3 self-hosted weights are non-commercial. Set TIMESFM3_NONCOMMERCIAL_ACK=true only for eligible non-commercial evaluation; use an authorized Google Cloud endpoint for commercial workloads.")
    import numpy as np
    from timesfm3 import TimesFM3Evaluator, ModelConfig
    config=ModelConfig(checkpoint_path=os.getenv("TIMESFM3_CHECKPOINT","google/timesfm-3.0-pytorch"),
                       per_core_batch_size=1,device=os.getenv("FORECAST_DEVICE","auto"))
    model=TimesFM3Evaluator(config)
    y=frame[target].to_numpy(dtype=np.float32).reshape(1,-1)
    cov=frame[xcols].to_numpy(dtype=np.float32).T if xcols else None
    kwargs={"contexts":[y],"horizon":horizon,"return_quantiles":True,"use_symmetric_averaging":False}
    if cov is not None: kwargs["past_only_covariates"]=[cov]
    if future_covariates is not None and xcols:
        kwargs["past_future_covariates"]=[np.concatenate([cov, future_covariates[xcols].to_numpy(dtype=np.float32).T],axis=1)]
    out=list(model.predict_batch(**kwargs))[0]
    forecast=np.asarray(out.forecast)[0].astype(float).tolist()
    q=np.asarray(out.quantiles)[0]
    # TimesFM-3 returns nine deciles; take 10th and 90th.
    return {"forecast":forecast,"lower":q[:,0].astype(float).tolist(),"upper":q[:,-1].astype(float).tolist(),
            "median":q[:,4].astype(float).tolist(),"interval_method":"TimesFM-3 native quantiles",
            "covariate_assumption":"Selected X channels are passed as past-only covariates and, when uploaded, concatenated with known-future values as past_future_covariates."}

def _moment(frame,target,xcols,horizon,future_covariates=None):
    """MOMENT pretrained forecasting head; univariate target channel."""
    import torch
    from momentfm import MOMENTPipeline
    device=os.getenv("FORECAST_DEVICE","cuda" if torch.cuda.is_available() else "cpu")
    model=MOMENTPipeline.from_pretrained(os.getenv("MOMENT_CHECKPOINT","AutonLab/MOMENT-1-large"),
        model_kwargs={"task_name":"forecasting","forecast_horizon":horizon,
                      "head_dropout":0.1,"weight_decay":0,"freeze_encoder":True,
                      "freeze_embedder":True,"freeze_head":False})
    model.init(); model.to(device); model.eval()
    values=frame[target].tail(512).to_numpy(dtype=np.float32).reshape(1,1,-1)
    x=torch.as_tensor(values,device=device)
    mask=torch.ones((1,x.shape[-1]),dtype=torch.bool,device=device)
    with torch.no_grad(): output=model(x_enc=x,input_mask=mask)
    forecast=output.forecast.detach().cpu().numpy().reshape(-1,horizon)[0]
    return {"forecast":forecast.astype(float).tolist(),"lower":None,"upper":None,
            "interval_method":"Empirical rolling-origin residual calibration",
            "covariate_assumption":"MOMENT adapter currently forecasts the target channel only; X variables are not consumed."}

def _custom_adapter(name,frame,target,xcols,horizon,future_covariates=None):
    """Checkpoint-specific Mamba/Transformer adapters use a documented Python callable contract."""
    mapping=json.loads(os.getenv("FORECAST_CUSTOM_ADAPTERS","{}"))
    spec=mapping.get(name)
    if not spec or ":" not in spec:
        raise RuntimeError(f"No {name} adapter configured. Set FORECAST_CUSTOM_ADAPTERS JSON to a module:function callable.")
    module_name,function_name=spec.split(":",1)
    fn=getattr(importlib.import_module(module_name),function_name)
    return fn(frame,target,xcols,horizon,future_covariates=future_covariates)

def _moirai2(frame,target,horizon):
    # Moirai 2.0 is univariate; its public forecast API returns quantiles [batch, quantile, horizon].
    from uni2ts.model.moirai2 import Moirai2Forecast,Moirai2Module
    ckpt=os.getenv("MOIRAI2_CHECKPOINT",os.getenv("MOIRAI_CHECKPOINT","Salesforce/moirai-2.0-R-small"))
    module=Moirai2Module.from_pretrained(ckpt)
    model=Moirai2Forecast(module=module,prediction_length=horizon,context_length=min(4000,len(frame)),
                          target_dim=1,feat_dynamic_real_dim=0,past_feat_dynamic_real_dim=0)
    values=frame[target].to_numpy(dtype=np.float32).reshape(-1,1)
    output=model.predict([values])
    arr=output.detach().cpu().numpy() if hasattr(output,"detach") else np.asarray(output)
    if arr.ndim == 4:
        # Official output shape: [batch, quantile, horizon, target_dim].
        q=arr[0,:,:,0]
    elif arr.ndim == 3:
        q=arr[0]
    else:
        raise ValueError(f"Unexpected Moirai-2 output shape {arr.shape}.")
    if q.shape[0] < 3: raise ValueError(f"Unexpected Moirai quantile shape: {q.shape}")
    lower=q[0,:horizon]; median=q[q.shape[0]//2,:horizon]; upper=q[-1,:horizon]
    return {"forecast":median.astype(float).tolist(),"lower":lower.astype(float).tolist(),
            "upper":upper.astype(float).tolist(),
            "interval_method":"Moirai-2 native quantile forecast",
            "covariate_assumption":"Moirai 2.0 adapter is univariate; X variables are not injected. Use Chronos-2 or TimesFM-3 when covariate conditioning is required."}

def _tft(frame,target,xcols,horizon,future_covariates=None):
    """Temporal Fusion Transformer adapter (optional pytorch-forecasting dependency).

    Known-future covariates are the uploaded X columns (or the last observed X
    carried forward), plus calendar features. Native 0.1/0.5/0.9 quantile heads
    are returned; run_benchmarks additionally calibrates them on rolling-origin
    residuals for consistency with the other adapters.
    """
    try:
        import lightning.pytorch as pl
        import torch
        from pytorch_forecasting import QuantileLoss,TemporalFusionTransformer,TimeSeriesDataSet
    except ImportError as exc:
        raise RuntimeError("TFT requires the optional pytorch-forecasting package and Lightning. Install requirements-enterprise.txt or pip install pytorch-forecasting.") from exc

    h=int(horizon)
    if h<1: raise ValueError("TFT horizon must be at least one step.")
    xcols=list(xcols or [])
    data=frame[[target]+xcols].astype(float).copy()
    data=data.reset_index()
    data=data.rename(columns={data.columns[0]:"timestamp"})
    data["timestamp"]=pd.to_datetime(data["timestamp"],errors="coerce")
    data=data.dropna(subset=["timestamp"]).sort_values("timestamp").reset_index(drop=True)
    if len(data)<max(40,2*h+8):
        raise ValueError(f"TFT requires at least {max(40,2*h+8)} observations for horizon {h}; got {len(data)}.")
    data["series_id"]="series_1"
    data["time_idx"]=np.arange(len(data),dtype=int)
    data["day_of_week"]=data["timestamp"].dt.dayofweek.astype(float)
    data["day_of_year"]=data["timestamp"].dt.dayofyear.astype(float)
    known=["time_idx","day_of_week","day_of_year"]+xcols

    validation_rows=h if len(data)-h>=h+16 else 0
    train_df=data.iloc[:-validation_rows] if validation_rows else data
    encoder_length=min(int(os.getenv("TFT_MAX_ENCODER_LENGTH","60")),len(train_df)-h-1)
    if encoder_length<4:
        raise ValueError("TFT needs more historical rows for the requested horizon.")
    training=TimeSeriesDataSet(
        train_df,
        time_idx="time_idx",
        target=target,
        group_ids=["series_id"],
        static_categoricals=["series_id"],
        max_encoder_length=encoder_length,
        max_prediction_length=h,
        time_varying_known_reals=known,
        time_varying_unknown_reals=[target],
        allow_missing_timesteps=False,
    )
    batch_size=int(os.getenv("TFT_BATCH_SIZE","64"))
    train_dataloader=training.to_dataloader(train=True,batch_size=batch_size,num_workers=0)
    val_dataloader=None
    if validation_rows:
        try:
            validation=TimeSeriesDataSet.from_dataset(
                training,data,min_prediction_idx=int(train_df["time_idx"].max())+1,stop_randomization=True)
            if len(validation)>0:
                val_dataloader=validation.to_dataloader(train=False,batch_size=batch_size,num_workers=0)
        except Exception:
            val_dataloader=None

    accelerator=os.getenv("TFT_ACCELERATOR") or ("gpu" if torch.cuda.is_available() else "cpu")
    trainer_kwargs={"max_epochs":int(os.getenv("TFT_MAX_EPOCHS","15")),"accelerator":accelerator,
                    "devices":1,"gradient_clip_val":0.1,"enable_checkpointing":False,
                    "logger":False,"enable_progress_bar":False,"enable_model_summary":False}
    limit_batches=int(os.getenv("TFT_LIMIT_TRAIN_BATCHES","0"))
    if limit_batches>0: trainer_kwargs["limit_train_batches"]=limit_batches
    trainer=pl.Trainer(**trainer_kwargs)
    model=TemporalFusionTransformer.from_dataset(
        training,
        learning_rate=float(os.getenv("TFT_LEARNING_RATE","0.03")),
        hidden_size=int(os.getenv("TFT_HIDDEN_SIZE","16")),
        attention_head_size=int(os.getenv("TFT_ATTENTION_HEADS","2")),
        dropout=0.1,
        hidden_continuous_size=int(os.getenv("TFT_HIDDEN_CONTINUOUS_SIZE","8")),
        loss=QuantileLoss(quantiles=QUANTILES),
        log_interval=10,
        reduce_on_plateau_patience=4,
    )
    trainer.fit(model,train_dataloaders=train_dataloader,val_dataloaders=val_dataloader)

    last_ts=data["timestamp"].iloc[-1]
    inferred=pd.infer_freq(data["timestamp"])
    if inferred:
        future_dates=pd.date_range(last_ts,periods=h+1,freq=inferred)[1:]
    else:
        step=data["timestamp"].diff().dropna().median()
        if pd.isna(step) or step<=pd.Timedelta(0): step=pd.Timedelta(days=1)
        future_dates=pd.date_range(last_ts+step,periods=h,freq=step)
    last_row=data.iloc[-1]
    base_idx=int(last_row["time_idx"])
    future_rows=[]
    for step_idx in range(h):
        ts=future_dates[step_idx]
        row={"timestamp":ts,target:0.0,"series_id":"series_1","time_idx":base_idx+1+step_idx,
             "day_of_week":float(ts.dayofweek),"day_of_year":float(ts.dayofyear)}
        for col in xcols:
            if future_covariates is not None and col in future_covariates.columns and step_idx<len(future_covariates):
                row[col]=float(future_covariates[col].iloc[step_idx])
            else:
                row[col]=float(last_row[col])
        future_rows.append(row)
    predict_df=pd.concat([data,pd.DataFrame(future_rows)],ignore_index=True)
    prediction_dataset=TimeSeriesDataSet.from_dataset(
        training,predict_df,predict=True,stop_randomization=True)
    prediction_loader=prediction_dataset.to_dataloader(train=False,batch_size=batch_size,num_workers=0)
    raw=model.predict(prediction_loader,mode="raw",return_x=True,
                      trainer_kwargs={"accelerator":accelerator,"logger":False,"enable_progress_bar":False})
    output=getattr(raw,"output",raw)
    if isinstance(output,dict):
        prediction=output.get("prediction")
    elif isinstance(output,(tuple,list)):
        prediction=output[0]
    else:
        prediction=getattr(raw,"prediction",output)
    arr=prediction.detach().cpu().numpy() if hasattr(prediction,"detach") else np.asarray(prediction)
    if arr.ndim==3: arr=arr[0]
    levels=getattr(model,"quantiles",None)
    if levels is None:
        levels=getattr(getattr(model,"loss",None),"quantiles",None)
    if hasattr(levels,"detach"): levels=levels.detach().cpu().numpy()
    levels=np.asarray(levels,dtype=float).ravel() if levels is not None else np.asarray(QUANTILES,dtype=float)
    if arr.ndim==2:
        if arr.shape==(h,len(levels)): matrix=arr
        elif arr.shape==(len(levels),h): matrix=arr.T
        else: raise ValueError(f"Unexpected TFT prediction shape {arr.shape} for {len(levels)} quantiles.")
    elif arr.ndim==1 and len(levels)==1:
        matrix=arr.reshape(-1,1)
    else:
        raise ValueError(f"Unexpected TFT prediction shape {arr.shape}.")
    def _col(q):
        return matrix[:,int(np.argmin(np.abs(levels-q)))].astype(float)[:h].tolist()
    median=_col(0.5); lower=_col(0.1); upper=_col(0.9)
    return {"forecast":median,"lower":lower,"upper":upper,"median":median,
            "interval_method":"Temporal Fusion Transformer native 10th/50th/90th quantile heads",
            "covariate_assumption":"Uploaded future-known X values are used at each forecast step; otherwise the last observed X value is carried forward. time_idx, day_of_week and day_of_year are known-future real features."}

def rolling_origin_backtest(frame,target,xcols,model_name,horizon,folds=3,adapter=None):
    """Expanding-window rolling-origin h-step validation on the shared protocol.

    Future covariates in each backtest fold are carried forward from the origin,
    matching the production forecast path when no future-known CSV is supplied.
    Coverage is leave-one-origin-out so calibration residuals are not reused to
    score the same intervals.
    """
    if adapter is None:
        adapter={"chronos2":_chronos2,"timesfm3":_timesfm3,
                 "moirai2":lambda f,t,x,h,**kw:_moirai2(f,t,h),"moment":_moment,"tft":_tft,"mamba":lambda f,t,x,h,**kw:_custom_adapter("mamba",f,t,x,h,**kw),"transformer":lambda f,t,x,h,**kw:_custom_adapter("transformer",f,t,x,h,**kw),"sarimax":_sarimax,"prophet":_prophet}[model_name]
    n=len(frame)
    count=min(int(folds),max(1,(n-30)//max(1,horizon)))
    origins=[n-horizon*(count-i) for i in range(count)]
    groups=[]
    for cut in origins:
        history=frame.iloc[:cut]
        truth=frame[target].iloc[cut:cut+horizon].to_numpy(dtype=float)
        if len(truth)!=horizon: continue
        future_x=_carry_forward_frame(history,xcols,horizon)
        output=adapter(history,target,xcols,horizon,future_covariates=future_x)
        pred=np.asarray(output["forecast"],dtype=float)[:horizon]
        if len(pred)!=horizon: continue
        group={"origin":str(history.index[-1]),"actual":truth.tolist(),"pred":pred.tolist(),
               "base_lo":None,"base_hi":None}
        lower=output.get("lower"); upper=output.get("upper")
        if lower is not None and upper is not None:
            lo=np.asarray(lower,dtype=float)[:horizon]; hi=np.asarray(upper,dtype=float)[:horizon]
            if len(lo)==horizon and len(hi)==horizon:
                group["base_lo"]=lo.tolist(); group["base_hi"]=hi.tolist()
        groups.append(group)
    if not groups: raise ValueError("Rolling-origin backtest produced no valid folds.")
    stats=_residual_calibration(groups)
    return {"folds":len(groups),"observations":len(stats["actual"]),
            "mae":stats["mae"],"rmse":stats["rmse"],"mape":stats["mape"],
            "residual_q10":stats["residual_q10"],"residual_q90":stats["residual_q90"],
            "base_interval_coverage":stats["base_interval_coverage"],
            "calibrated_interval_coverage":stats["calibrated_interval_coverage"],
            "coverage_method":"leave-one-origin-out residual quantiles",
            "covariate_assumption":"Backtest folds carry forward last observed X at each origin.",
            "validation_method":"expanding-window rolling-origin h-step"}

def apply_rolling_origin_scores(results):
    """Promote shared h-step rolling-origin metrics to the ranking fields.

    Champion selection compares every adapter on one protocol. One-step
    walk-forward metrics remain available as diagnostics but are never mixed
    into the champion ranking, and results without rolling-origin scoring
    cannot win on a different metric definition.
    """
    for result in results:
        scoring=result.get("rolling_origin")
        if scoring:
            result.update({k:scoring[k] for k in ("mae","rmse","mape")})
            result["evaluation_protocol"]=scoring.get("validation_method","rolling-origin h-step")
        else:
            result.update({"mae":None,"rmse":None,"mape":None})
            result["evaluation_protocol"]="unavailable"
    return results

def run_benchmarks(path,target,xcols,models,horizon,freq="D",progress_callback=None,future_covariates_path=None):
    frame=pd.read_csv(path,index_col=0,parse_dates=True)
    future_covariates=None
    if future_covariates_path:
        future_covariates=pd.read_csv(future_covariates_path,index_col=0,parse_dates=True)[xcols]
        if len(future_covariates)!=horizon: raise ValueError("Future covariate rows must equal forecast horizon.")
    results=[]
    for name in models:
        try:
            if name in {"histgb","catboost","xgboost","lightgbm"}:
                result=_tree_forecast(frame,target,xcols,name,horizon,future_covariates)
            elif name in {"sarimax","prophet"}:
                adapter=_sarimax if name=="sarimax" else _prophet
                result=adapter(frame,target,xcols,horizon,future_covariates)
                result["rolling_origin"]=rolling_origin_backtest(frame,target,xcols,name,horizon,folds=3,adapter=adapter)
                result.update({k:result["rolling_origin"][k] for k in ("mae","rmse","mape")})
                result["lower"]=(np.asarray(result["forecast"])+result["rolling_origin"]["residual_q10"]).tolist()
                result["upper"]=(np.asarray(result["forecast"])+result["rolling_origin"]["residual_q90"]).tolist()
                result["interval_method"]+="; calibrated using rolling-origin residuals"
            elif name=="chronos2":
                result=_chronos2(frame,target,xcols,horizon,future_covariates)
                result.update({"mae":None,"rmse":None,"mape":None})
                result["rolling_origin"]=rolling_origin_backtest(frame,target,xcols,name,horizon,folds=3)
                result.update({k:result["rolling_origin"][k] for k in ("mae","rmse","mape")})
                result["lower"]=(np.asarray(result["forecast"])+result["rolling_origin"]["residual_q10"]).tolist()
                result["upper"]=(np.asarray(result["forecast"])+result["rolling_origin"]["residual_q90"]).tolist()
                result["interval_method"]="Native quantiles calibrated using expanding-window rolling-origin residuals"
            elif name=="timesfm3":
                result=_timesfm3(frame,target,xcols,horizon,future_covariates)
                result.update({"mae":None,"rmse":None,"mape":None})
                result["rolling_origin"]=rolling_origin_backtest(frame,target,xcols,name,horizon,folds=3)
                result.update({k:result["rolling_origin"][k] for k in ("mae","rmse","mape")})
                result["lower"]=(np.asarray(result["forecast"])+result["rolling_origin"]["residual_q10"]).tolist()
                result["upper"]=(np.asarray(result["forecast"])+result["rolling_origin"]["residual_q90"]).tolist()
                result["interval_method"]="Native quantiles calibrated using expanding-window rolling-origin residuals"
            elif name=="tft":
                result=_tft(frame,target,xcols,horizon,future_covariates)
                result.update({"mae":None,"rmse":None,"mape":None})
                result["rolling_origin"]=rolling_origin_backtest(frame,target,xcols,name,horizon,folds=3,adapter=_tft)
                result.update({k:result["rolling_origin"][k] for k in ("mae","rmse","mape")})
                result["lower"]=(np.asarray(result["forecast"])+result["rolling_origin"]["residual_q10"]).tolist()
                result["upper"]=(np.asarray(result["forecast"])+result["rolling_origin"]["residual_q90"]).tolist()
                result["interval_method"]="TFT native 10th/50th/90th quantile heads calibrated using expanding-window rolling-origin residuals"
            elif name=="moment":
                result=_moment(frame,target,xcols,horizon,future_covariates)
                result["rolling_origin"]=rolling_origin_backtest(frame,target,xcols,name,horizon,folds=3)
                result.update({k:result["rolling_origin"][k] for k in ("mae","rmse","mape")})
                result["lower"]=(np.asarray(result["forecast"])+result["rolling_origin"]["residual_q10"]).tolist()
                result["upper"]=(np.asarray(result["forecast"])+result["rolling_origin"]["residual_q90"]).tolist()
            elif name in {"mamba","transformer"}:
                adapter=lambda f,t,x,h,**kw:_custom_adapter(name,f,t,x,h,**kw)
                result=adapter(frame,target,xcols,horizon,future_covariates)
                result["rolling_origin"]=rolling_origin_backtest(frame,target,xcols,name,horizon,folds=3,adapter=adapter)
                result.update({k:result["rolling_origin"][k] for k in ("mae","rmse","mape")})
                result["lower"]=(np.asarray(result["forecast"])+result["rolling_origin"]["residual_q10"]).tolist()
                result["upper"]=(np.asarray(result["forecast"])+result["rolling_origin"]["residual_q90"]).tolist()
            elif name=="moirai2":
                result=_moirai2(frame,target,horizon)
                result.update({"mae":None,"rmse":None,"mape":None})
                result["rolling_origin"]=rolling_origin_backtest(frame,target,xcols,name,horizon,folds=3)
                result.update({k:result["rolling_origin"][k] for k in ("mae","rmse","mape")})
                result["lower"]=(np.asarray(result["forecast"])+result["rolling_origin"]["residual_q10"]).tolist()
                result["upper"]=(np.asarray(result["forecast"])+result["rolling_origin"]["residual_q90"]).tolist()
                result["interval_method"]="Moirai-2 native quantiles calibrated using expanding-window rolling-origin residuals"
            else:
                result={"error":"Unknown or not-yet-implemented model adapter."}
            result["model"]=name
        except Exception as exc:
            result={"model":name,"error":f"{type(exc).__name__}: {exc}"}
        results.append(result)
        if progress_callback:
            progress_callback(len(results), len(models), name)
    return results
