from pathlib import Path
import tempfile, json
from fastapi import FastAPI, Request, UploadFile, File, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from . import workflow

app=FastAPI(title="Multivariate Forecasting Workbench")
templates=Jinja2Templates(directory="app/templates")
UPLOAD=Path("data/uploads"); UPLOAD.mkdir(parents=True,exist_ok=True)

@app.get("/",response_class=HTMLResponse)
def home(request:Request):
    return templates.TemplateResponse("index.html",{"request":request})

@app.post("/upload",response_class=HTMLResponse)
async def upload(request:Request,file:UploadFile=File(...)):
    if not file.filename.lower().endswith(".csv"): raise HTTPException(400,"CSV only")
    p=UPLOAD/(next(tempfile._get_candidate_names())+"_"+Path(file.filename).name)
    p.write_bytes(await file.read())
    import pandas as pd
    cols=list(pd.read_csv(p,nrows=2).columns)
    return templates.TemplateResponse("config.html",{"request":request,"path":str(p),"columns":cols})

@app.post("/jobs")
def create(path:str=Form(...),ts:str=Form(...),target:str=Form(...),xcols:list[str]=Form([]),models:list[str]=Form(["histgb"]),freq:str=Form("D"),horizon:int=Form(7)):
    job=workflow.start(path,ts,target,xcols,models,max(1,min(horizon,365)))
    workflow.JOBS[job].update(path=path,ts=ts,target=target,xcols=xcols,models=models,freq=freq,horizon=horizon)
    return RedirectResponse(f"/jobs/{job}",status_code=303)

@app.get("/jobs/{job}",response_class=HTMLResponse)
def status(request:Request,job:str):
    if job not in workflow.JOBS: raise HTTPException(404)
    return templates.TemplateResponse("job.html",{"request":request,"job":workflow.JOBS[job],"id":job})

@app.post("/jobs/{job}/approve/{stage}")
def approve(job:str,stage:str):
    if job not in workflow.JOBS: raise HTTPException(404)
    workflow.approve(job,stage)
    return RedirectResponse(f"/jobs/{job}",status_code=303)
