import importlib.util
import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import adfuller, kpss
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.ensemble import HistGradientBoostingRegressor

def diagnostics(df, cols):
    out={}
    for c in cols:
        s=pd.to_numeric(df[c],errors="coerce").dropna()
        try: a=float(adfuller(s)[1]) if len(s)>20 else None
        except Exception: a=None
        try: k=float(kpss(s,nlags="auto")[1]) if len(s)>20 else None
        except Exception: k=None
        out[c]={"adf_p":a,"kpss_p":k,"stationary":bool(a is not None and k is not None and a<.05 and k>=.05)}
    return out

def make_features(df,target,xcols):
    z=pd.DataFrame(index=df.index)
    for lag in (1,2,3,7,14):
        z[f"{target}_lag_{lag}"]=df[target].shift(lag)
    for c in xcols:
        z[c]=df[c]
        z[f"{c}_lag1"]=df[c].shift(1)
    z["rolling_mean_7"]=df[target].shift(1).rolling(7).mean()
    z["dow"]=df.index.dayofweek
    z["month"]=df.index.month
    z["y"]=df[target]
    return z.dropna()

def run_models(df,target,xcols,models,horizon):
    z=make_features(df,target,xcols); cut=int(len(z)*.8)
    tr,te=z.iloc[:cut],z.iloc[cut:]
    Xtr,ytr=tr.drop(columns="y"),tr.y
    Xte,yte=te.drop(columns="y"),te.y
    results=[]
    for name in models:
        try:
            if name=="catboost":
                from catboost import CatBoostRegressor
                m=CatBoostRegressor(iterations=300,verbose=False,random_seed=42)
            elif name=="xgboost":
                from xgboost import XGBRegressor
                m=XGBRegressor(n_estimators=300,max_depth=5,learning_rate=.04,objective="reg:squarederror")
            elif name=="lightgbm":
                from lightgbm import LGBMRegressor
                m=LGBMRegressor(n_estimators=300,verbosity=-1)
            else:
                m=HistGradientBoostingRegressor(max_iter=200)
            m.fit(Xtr,ytr); p=m.predict(Xte)
            mae=float(mean_absolute_error(yte,p)); rmse=float(np.sqrt(mean_squared_error(yte,p)))
            results.append({"model":name,"mae":mae,"rmse":rmse,"mape":float(np.mean(np.abs((yte-p)/np.maximum(np.abs(yte),1e-8)))*100)})
        except Exception as e: results.append({"model":name,"error":str(e)})
    return sorted(results,key=lambda r:r.get("rmse",float("inf")))
