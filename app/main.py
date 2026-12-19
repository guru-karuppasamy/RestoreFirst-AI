from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
from io import BytesIO
import os, base64, binascii, secrets
import qrcode
from fastapi import FastAPI,HTTPException,Request
from fastapi.responses import HTMLResponse,Response
from pydantic import BaseModel,Field,model_validator
from .catalog import DEMO_SCENARIO
from .engine import NetworkModel,simulate
from . import store
from .predictor import estimator,CAUSES
app=FastAPI(title="RestoreFirst AI 4")
ROOT=Path(__file__).resolve().parents[1]
@app.middleware("http")
async def no_cache(request,call_next):
    password=os.environ.get("RESTOREFIRST_DEMO_PASSWORD","")
    if request.url.path!="/health":
        if os.environ.get("RESTOREFIRST_REQUIRE_AUTH")=="1" and not password:
            return Response("Demo access has not been configured.",status_code=503)
        if password:
            header=request.headers.get("Authorization","")
            try:
                scheme, token=header.split(" ",1)
                supplied=base64.b64decode(token,validate=True)
                valid=scheme.lower()=="basic" and secrets.compare_digest(supplied,("judge:"+password).encode("utf-8"))
            except (ValueError,binascii.Error):
                valid=False
            if not valid:
                return Response("Enter the evaluator demo credentials.",status_code=401,
                                headers={"WWW-Authenticate":'Basic realm="RestoreFirst evaluator demo", charset="UTF-8"', "Cache-Control":"no-store"})
    if password and request.method not in ("GET","HEAD","OPTIONS"):
        origin=request.headers.get("Origin")
        if request.headers.get("Sec-Fetch-Site")=="cross-site" or (origin and urlsplit(origin).netloc!=request.headers.get("Host")):
            return Response("Cross-site exercise updates are forbidden.",status_code=403)
    response=await call_next(request);response.headers["Cache-Control"]="no-store, max-age=0";return response
@app.get("/health",include_in_schema=False)
def health():return {"status":"ok"}
def asset_check(id):
    if id not in store.get_state()["reports"]:raise HTTPException(404,"Unknown asset")
@app.get("/",response_class=HTMLResponse)
@app.get("/report/{asset_id}",response_class=HTMLResponse)
def page(asset_id:str|None=None):
    if asset_id:asset_check(asset_id)
    return (ROOT/"templates"/"index.html").read_text(encoding="utf-8")
class Report(BaseModel):
    condition:Literal["unknown","intact","damaged","blocked"]
    observed:Literal["unknown","online","offline","backup"]
    outage_cause:Literal["unknown","dependency"]="unknown"
    backup_hours:int=Field(0,ge=0,le=72)
    notes:str=Field("",max_length=1000)
    cost:int=Field(ge=0,le=100000000)
    hours:int=Field(ge=1,le=72)
    crews:int=Field(ge=1,le=8)
    @model_validator(mode="after")
    def validate_report(self):
        if self.observed=="backup" and (self.condition!="intact" or self.backup_hours<1):raise ValueError("Backup requires confirmed intact equipment and positive remaining hours.")
        if self.observed=="online" and self.condition in ("damaged","blocked"):raise ValueError("Confirmed damaged/blocked assets are treated as unavailable; select offline.")
        if self.observed!="backup":self.backup_hours=0
        if self.condition!="intact" or self.observed!="offline":self.outage_cause="unknown"
        return self
class Asset(BaseModel):
    name:str=Field(min_length=2,max_length=80)
    kind:Literal["Road","Power","Water","Telecom","Healthcare","Shelter","Drainage","Other"]
    weight:int=Field(3,ge=1,le=10)
    cost:int=Field(ge=0,le=100000000)
    hours:int=Field(ge=1,le=72)
    crews:int=Field(1,ge=1,le=8)
    deps:list[str]=Field(default_factory=list,max_length=20)
    access:list[str]=Field(default_factory=list,max_length=20)
    @model_validator(mode="after")
    def validate_name(self):
        self.name=self.name.strip()
        if len(self.name)<2:raise ValueError("Enter a descriptive name.")
        return self
def state():
    s=store.get_state();m=NetworkModel(s["assets"]);layout=m.layout()
    assets=[dict(a,**layout["positions"].get(a["id"],{})) for a in s["assets"]]
    return dict(**{k:v for k,v in s.items() if k!="assets"},assets=assets,edges=[list(e) for e in m.graph.edges],
        layout={"width":layout["width"],"height":layout["height"]},
        initial=m.snapshot(m.prepare(s["reports"]),{},0),demo=DEMO_SCENARIO,causes=CAUSES,
        completed_spend=sum(x["cost"] for x in s["completions"]),max_assets=store.MAX_ASSETS)
@app.get("/api/state")
def get_state():return state()
@app.post("/api/demo")
def demo():store.reset(True);return state()
@app.post("/api/reset")
def reset():store.reset();return state()
@app.post("/api/assets",status_code=201)
def add_asset(body:Asset):
    try:return store.register(body.model_dump())
    except ValueError as e:raise HTTPException(400,str(e))
@app.put("/api/report/{asset_id}")
def report(asset_id:str,body:Report):
    try:return store.replace_report(dict(asset_id=asset_id,**body.model_dump()))
    except KeyError:raise HTTPException(404,"Unknown asset")
    except ValueError as e:raise HTTPException(400,str(e))
class Complete(BaseModel):
    revision:int=Field(ge=0)
    budget:int=Field(ge=0,le=100000000)
@app.post("/api/complete/{asset_id}")
def complete(asset_id:str,body:Complete):
    try:store.complete(asset_id,body.revision,body.budget);return state()
    except KeyError:raise HTTPException(404,"Unknown asset")
    except store.Conflict as e:raise HTTPException(409,str(e))
@app.get("/api/qr/{asset_id}")
def qr(asset_id:str,base:str):
    asset_check(asset_id)
    try:u=urlsplit(base)
    except ValueError:raise HTTPException(400,"Invalid base URL")
    if len(base)>220 or u.scheme not in ("http","https") or not u.hostname or u.username or u.password or u.path not in ("","/") or u.query or u.fragment:raise HTTPException(400,"Enter a base URL like http://192.168.1.10:8003")
    b=BytesIO();qrcode.make(f"{base.rstrip('/')}/report/{asset_id}",box_size=6,border=4).save(b,format="PNG")
    return Response(b.getvalue(),media_type="image/png")
class Plan(BaseModel):
    title:str=Field("Flood exercise",max_length=100)
    description:str=Field("",max_length=2000)
    state:str=Field("Tamil Nadu",max_length=100)
    cause:str="Heavy rain"
    month:int=Field(12,ge=1,le=12)
    budget:int=Field(ge=0,le=100000000)
    crews:int=Field(ge=1,le=8)
    horizon:int=Field(ge=1,le=72)
@app.post("/api/plan")
def plan(body:Plan):
    s=store.get_state()
    if not s["assets"]:raise HTTPException(400,"Register at least one asset or load the demo before planning.")
    committed=sum(x["cost"] for x in s["completions"])
    if body.budget<committed:raise HTTPException(400,"Total exercise budget cannot be below completed repair costs.")
    if body.cause not in CAUSES:raise HTTPException(400,"Unknown flood cause")
    try:ml=estimator().predict(body.state,body.cause,body.month)
    except ValueError as e:raise HTTPException(400,str(e))
    result=simulate(s["reports"],body.budget-committed,body.crews,body.horizon,s["assets"])
    return dict(**result,scenario=body.model_dump(),reports=s["reports"],ml=ml,assets=s["assets"],revision=s["revision"],
      completed_spend=committed,completions=s["completions"],total_budget=body.budget)
@app.get("/api/model")
def model():
    e=estimator();return dict(states=e.states,metrics=e.info,causes=CAUSES)
