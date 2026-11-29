"""Versioned artifact storage: S3-compatible object store in production, local disk for development."""
import os,hashlib,json
from pathlib import Path
from datetime import datetime,timezone
def store_artifact(path,job_id,kind,metadata=None):
    path=Path(path); digest=hashlib.sha256(path.read_bytes()).hexdigest()
    version=os.getenv("MODEL_VERSION","dev")
    key=f"forecasting/{job_id}/{kind}/{version}/{path.name}"
    bucket=os.getenv("ARTIFACT_BUCKET")
    if bucket:
        import boto3
        client=boto3.client("s3",endpoint_url=os.getenv("S3_ENDPOINT_URL"),
                            region_name=os.getenv("AWS_REGION"))
        client.upload_file(str(path),bucket,key,ExtraArgs={"Metadata":{"sha256":digest,"model-version":version}})
        uri=f"s3://{bucket}/{key}"
    else:
        if os.getenv("ENVIRONMENT","development")=="production":
            raise RuntimeError("ARTIFACT_BUCKET is required in production; local artifact storage is disabled.")
        root=Path(os.getenv("ARTIFACT_LOCAL_DIR","data/artifacts")); dest=root/key
        dest.parent.mkdir(parents=True,exist_ok=True); dest.write_bytes(path.read_bytes())
        uri=str(dest.resolve())
    manifest={"uri":uri,"sha256":digest,"model_version":version,"kind":kind,
              "created_at":datetime.now(timezone.utc).isoformat(),**(metadata or {})}
    manifest_path=path.with_suffix(path.suffix+".manifest.json")
    manifest_path.write_text(json.dumps(manifest,indent=2,default=str))
    return manifest
