"""Immutable model/experiment version metadata stored with experiment payloads."""
import hashlib, json
from datetime import datetime, timezone
def model_version(model_name:str,config:dict,code_revision:str|None=None)->dict:
    canonical=json.dumps(config,sort_keys=True,default=str,separators=(",",":"))
    digest=hashlib.sha256(canonical.encode()).hexdigest()[:16]
    return {"model_name":model_name,"model_version":digest,"config":config,
            "code_revision":code_revision,"created_at":datetime.now(timezone.utc).isoformat()}
