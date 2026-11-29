"""Artifact storage adapter for local development and S3-compatible production object storage."""
import os
from pathlib import Path

def put_artifact(local_path:str,key:str)->str:
    bucket=os.getenv("ARTIFACT_BUCKET")
    if bucket:
        import boto3
        s3=boto3.client("s3",endpoint_url=os.getenv("S3_ENDPOINT_URL"),
                        region_name=os.getenv("AWS_REGION","us-east-1"))
        s3.upload_file(local_path,bucket,key,ExtraArgs={"ServerSideEncryption":"AES256"})
        return f"s3://{bucket}/{key}"
    if os.getenv("ENVIRONMENT","development")=="production":
        raise RuntimeError("ARTIFACT_BUCKET must be configured in production")
    dest=Path(os.getenv("ARTIFACT_LOCAL_DIR","data/artifacts"))/key
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(Path(local_path).read_bytes())
    return str(dest.resolve())

def materialize_artifact(uri:str)->str:
    if not uri.startswith("s3://"):
        return str(Path(uri).resolve())
    bucket_key=uri[5:]
    bucket,key=bucket_key.split("/",1)
    dest=Path(os.getenv("ARTIFACT_LOCAL_DIR","data/artifacts"))/"cache"/key
    dest.parent.mkdir(parents=True,exist_ok=True)
    if not dest.exists():
        import boto3
        s3=boto3.client("s3",endpoint_url=os.getenv("S3_ENDPOINT_URL"),
                        region_name=os.getenv("AWS_REGION","us-east-1"))
        s3.download_file(bucket,key,str(dest))
    return str(dest.resolve())
