"""Render a short UX walkthrough as MP4 for the repository."""
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
import subprocess, textwrap
W,H=1280,720
OUT=Path("docs/video_frames"); OUT.mkdir(parents=True,exist_ok=True)
try:
    title=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",36)
    body=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",23)
    small=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",17)
except OSError:
    title=body=small=ImageFont.load_default()
slides=[
("Forecasting Workbench","A guided multivariate forecasting journey",["Upload a historical CSV","Choose timestamp, target and drivers","Set frequency and forecast horizon"]),
("Data quality & approval","Human-in-the-loop review before compute",["Inspect missing values and time coverage","Review ADF / KPSS stationarity diagnostics","Reviewer approves or rejects the data"]),
("Forecast execution","Durable workflow with resumable checkpoints",["Redis + Celery durable job queue","LangGraph StateGraph checkpoints in PostgreSQL","CPU / GPU workers run approved model adapters"]),
("Compare model candidates","Walk-forward validation, not a random split",["Chronos-2 · TimesFM 3 · Moirai 2.0","Rolling-origin MAE / RMSE and interval coverage","Versioned model configuration and experiment history"]),
("Explain & approve","Interactive Plotly forecast with prediction bands",["Observed history and future forecast","Prediction intervals and SHAP feature impact","Reviewer selects and approves champion model"]),
("Operate with confidence","Production controls and observability",["OIDC JWT authentication and RBAC","Cancel / retry, artifact storage and audit trail","Prometheus metrics and deployment health"]),
]
for i,(heading,sub,bullets) in enumerate(slides):
    im=Image.new("RGB",(W,H),(246,248,252)); d=ImageDraw.Draw(im)
    d.rectangle((0,0,W,82),fill=(22,34,58))
    d.text((48,23),"FORECASTING WORKBENCH",font=body,fill="white")
    d.text((48,142),heading,font=title,fill=(22,34,58))
    d.text((48,205),sub,font=body,fill=(75,91,115))
    d.rounded_rectangle((48,270,1232,620),radius=20,fill="white",outline=(214,222,234),width=2)
    y=320
    for bullet in bullets:
        d.ellipse((88,y+9,104,y+25),fill=(39,112,226))
        d.text((130,y),bullet,font=body,fill=(37,50,72)); y+=88
    d.text((48,665),"Enterprise forecasting · UX walkthrough (illustrative UI)",font=small,fill=(105,118,139))
    d.text((1175,665),f"{i+1:02d}/06",font=small,fill=(105,118,139))
    im.save(OUT/f"frame-{i:02d}.png")
subprocess.run(["ffmpeg","-y","-framerate","1","-i",str(OUT/"frame-%02d.png"),"-vf","scale=1280:720,format=yuv420p","-c:v","libx264","-r","24","-movflags","+faststart","-pix_fmt","yuv420p","docs/forecasting-platform-demo.mp4"],check=True)
