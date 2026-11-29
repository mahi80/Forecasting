from PIL import Image,ImageDraw,ImageFont
import os,subprocess
W,H=1280,720; FPS=15; HOLD=2.2
OUT="docs/assets"; FRAMES="/tmp/forecast-demo-frames"
os.makedirs(OUT,exist_ok=True); os.makedirs(FRAMES,exist_ok=True)
font="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"; bold="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
def F(n,b=False): return ImageFont.truetype(bold if b else font,n)
BG="#0b1220"; PANEL="#111d30"; P2="#17263d"; TXT="#eef4ff"; MUT="#9db0ca"; BLUE="#4ea1ff"; GREEN="#34d399"; ORANGE="#fbbf24"; GRID="#263850"
def box(d,xy,fill,outline=None,r=14,w=2): d.rounded_rectangle(xy,radius=r,fill=fill,outline=outline,width=w)
def text(d,xy,s,n=20,c=TXT,b=False): d.text(xy,s,font=F(n,b),fill=c)
def make(title,sub,step):
 im=Image.new("RGB",(W,H),BG); d=ImageDraw.Draw(im); box(d,(38,28,1242,94),PANEL, r=18)
 text(d,(65,48),"FORECASTING WORKBENCH",23,TXT,True); text(d,(960,52),f"ENTERPRISE UX  •  {step}/6",15,MUT,True)
 text(d,(60,125),title,34,TXT,True); text(d,(60,173),sub,18,MUT)
 return im,d
def scene1():
 im,d=make("Start with your time-series data","Upload history, choose the target and add optional known-future drivers.",1)
 box(d,(60,230,1220,630),PANEL)
 box(d,(95,265,600,570),P2); text(d,(125,295),"1  Historical dataset",23,TXT,True); box(d,(125,350,565,485),"#0d1829",BLUE)
 text(d,(165,385),"sales_history.csv",23,TXT,True); text(d,(165,430),"12,450 rows  •  6 columns",16,MUT)
 box(d,(125,510,330,558),BLUE); text(d,(145,525),"Upload CSV",16,"#071322",True)
 box(d,(640,265,1185,570),P2); text(d,(675,295),"2  Forecast setup",23,TXT,True)
 for i,(a,b) in enumerate([("Timestamp","date"),("Target (Y)","demand"),("Regressors (X)","price, promo, temperature")]):
  y=350+i*62; text(d,(675,y),a,15,MUT); box(d,(850,y-7,1145,y+34),"#0d1829",GRID,8,1); text(d,(868,y+2),b,16,TXT)
 text(d,(675,535),"Optional: future_covariates.csv  •  14 rows",15,GREEN)
 return im
def scene2():
 im,d=make("Configure the forecast experiment","Choose the horizon and candidate models. Validation uses chronological data only.",2); box(d,(60,230,1220,630),PANEL)
 text(d,(95,270),"Forecast horizon",20,TXT,True); box(d,(95,315,480,370),P2); text(d,(120,331),"14 days",22,BLUE,True)
 text(d,(560,270),"Model candidates",20,TXT,True)
 for i,s in enumerate(["HistGradientBoosting","Chronos-2","TimesFM 3","Moirai 2.0","CatBoost / XGBoost"]):
  x=560+(i%2)*300; y=320+(i//2)*76; box(d,(x,y,x+270,y+54),P2,BLUE if i<3 else GRID,10,2 if i<3 else 1)
  text(d,(x+18,y+16),"✓" if i<3 else "□",19,GREEN if i<3 else MUT,True); text(d,(x+52,y+17),s,16,TXT)
 box(d,(95,520,315,568),GREEN); text(d,(118,535),"Create experiment",16,"#071322",True)
 text(d,(340,535),"Versioned model runs • walk-forward validation • prediction bands",15,MUT)
 return im
def scene3():
 im,d=make("Human-in-the-loop workflow","LangGraph pauses at explicit review gates. PostgreSQL stores checkpoints for safe resume.",3); box(d,(60,245,1220,620),PANEL)
 stages=[("Profile data",GREEN),("Review diagnostics",ORANGE),("Preprocess",GREEN),("Review training",ORANGE),("Train models",BLUE),("Approve champion",ORANGE)]
 for i,(s,col) in enumerate(stages):
  x=90+i*185; box(d,(x,335,x+150,425),P2,col); text(d,(x+14,357),f"{i+1:02d}",14,col,True); text(d,(x+14,387),s,14,TXT,True)
  if i<5: text(d,(x+155,368),"→",24,MUT,True)
 box(d,(95,475,1185,570),"#172b27",GREEN); text(d,(125,495),"APPROVAL REQUIRED",16,GREEN,True); text(d,(125,525),"Review diagnostics, add notes, then Approve & Resume or Reject.",18,TXT)
 return im
def scene4():
 im,d=make("Explore forecasts and uncertainty","Interactive Plotly view: observed history, future forecast and calibrated prediction interval.",4); box(d,(60,225,1220,630),PANEL)
 text(d,(95,260),"Demand forecast  •  Champion: Chronos-2",19,TXT,True)
 x0,y0,x1,y1=115,320,1150,560
 for k in range(5):
  y=y0+k*(y1-y0)/4; d.line((x0,y,x1,y),fill=GRID)
 for k in range(7):
  x=x0+k*(x1-x0)/6; d.line((x,y0,x,y1),fill=GRID)
 vals=[.45+.18*__import__("math").sin(i*.19)+.06*__import__("math").sin(i*.61)+i*.003 for i in range(70)]
 pts=[(x0+i*(x1-x0)*.72/69,y1-v*230) for i,v in enumerate(vals)]; d.line(pts,fill=BLUE,width=4)
 pred=[]
 for j in range(27):
  v=vals[-1]+j*.002+.07*__import__("math").sin((j+70)*.19); pred.append((pts[-1][0]+j*(x1-x0)*.28/26,y1-v*230))
 upper=[(x,y-28-j*.6) for j,(x,y) in enumerate(pred)]; lower=[(x,y+28+j*.6) for j,(x,y) in enumerate(pred)]
 d.polygon(upper+lower[::-1],fill="#1e4261"); d.line(pred,fill=GREEN,width=4); d.line((pts[-1][0],y0,pts[-1][0],y1),fill=ORANGE,width=2)
 text(d,(95,585),"MAE  12.4     RMSE  18.7     80% interval coverage  0.79",16,MUT)
 return im
def scene5():
 im,d=make("Operational controls built for deployment","Durable queue • role-based approvals • versioned artifacts • observability.",5)
 cards=[("SECURITY","OIDC / JWT","Viewer • Operator\nReviewer • Admin",BLUE),("EXECUTION","Celery + Redis","Retries • cancellation\nWorker redelivery",GREEN),("STATE","PostgreSQL","LangGraph checkpoints\nPersistent job history",ORANGE),("ARTIFACTS","S3-compatible","SHA-256 manifests\nModel provenance",GREEN),("MONITORING","Prometheus","Job metrics • logs\nHealth endpoints",BLUE)]
 for i,(a,b,c,col) in enumerate(cards):
  x=60+i*238; box(d,(x,260,x+210,535),PANEL,col); text(d,(x+18,292),a,14,col,True); text(d,(x+18,340),b,19,TXT,True)
  for j,line in enumerate(c.split("\n")): text(d,(x+18,410+j*30),line,15,MUT)
 text(d,(60,590),"Release gates: PostgreSQL restart • GPU tests • OIDC end-to-end • load and recovery tests",17,TXT,True)
 return im
def scene6():
 im,d=make("From raw data to governed forecasts","A complete, reviewable workflow — with human control at every critical decision.",6); box(d,(90,260,1190,570),PANEL, r=24)
 labels=[("UPLOAD","History + future X",BLUE),("VALIDATE","Leakage-safe CV",ORANGE),("FORECAST","Intervals + SHAP",GREEN),("APPROVE","Publish + audit",BLUE)]
 for i,(a,b,col) in enumerate(labels):
  x=160+i*270; text(d,(x,315),a,20,col,True); text(d,(x,410),b,18,TXT)
  if i<3: text(d,(x+165,310),"→",28,MUT,True)
 text(d,(160,500),"github.com/mahi80/Forecasting",21,MUT,True)
 return im
scenes=[scene1,scene2,scene3,scene4,scene5,scene6]
frames=[]; count=int(FPS*HOLD)
for idx,fn in enumerate(scenes):
 im=fn()
 for k in range(count):
  if k<5:
   from PIL import Image as I
   im2=I.new("RGB",(W,H),BG); im2=I.blend(im2,im,k/4)
  else: im2=im
  im2.save(f"{FRAMES}/{len(frames):04d}.jpg",quality=86)
  frames.append(1)
subprocess.run(["ffmpeg","-y","-framerate",str(FPS),"-i",f"{FRAMES}/%04d.jpg","-c:v","libx264","-preset","medium","-crf","27","-pix_fmt","yuv420p","-movflags","+faststart","-an",f"{OUT}/forecasting-workbench-demo.mp4"],check=True)
print(f"Rendered {OUT}/forecasting-workbench-demo.mp4")
