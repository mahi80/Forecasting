"""Lightweight immutable model/experiment provenance manifest."""
import os,importlib.metadata,platform,json
from datetime import datetime,timezone
def model_manifest(model_name,config=None):
    packages={}
    for name in ("langgraph","chronos-forecasting","timesfm","uni2ts","torch","scikit-learn","statsmodels"):
        try: packages[name]=importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError: pass
    return {"model_name":model_name,"model_version":os.getenv("MODEL_VERSION","unversioned"),
            "checkpoint":os.getenv(model_name.upper()+"_CHECKPOINT","library-default"),
            "git_commit":os.getenv("GIT_COMMIT","unknown"),"python":platform.python_version(),
            "packages":packages,"config":config or {},"created_at":datetime.now(timezone.utc).isoformat()}
