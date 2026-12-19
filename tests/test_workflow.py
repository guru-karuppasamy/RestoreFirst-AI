import os
from pathlib import Path
import pytest
import networkx as nx
from fastapi.testclient import TestClient
from app.main import app
from app.catalog import ASSETS
from app.engine import G, simulate, prepare_reports, snapshot
from app import store

@pytest.fixture
def client(monkeypatch,tmp_path):
    monkeypatch.setenv("RESTOREFIRST_DB", str(tmp_path/"test.db"))
    with TestClient(app) as c:
        yield c

def demo(c):
    r=c.post("/api/demo");assert r.status_code==200;return r.json()

def test_initial_unknown(client):
    s=client.get("/api/state").json()
    assert all(r["condition"]=="unknown" for r in s["reports"].values())
    assert s["initial"]["available"]==0

def test_graph():
    assert isinstance(G,nx.DiGraph)
    assert nx.is_directed_acyclic_graph(G)
    assert "SHELTER-01" in nx.descendants(G,"ELEC-01")
    assert not G.has_edge("ROAD-01","ELEC-01") # repair accessibility separate from service dependency

def test_demo_and_plan(client):
    state=demo(client)
    assert state["initial"]["available"]==2
    p=client.post("/api/plan",json={"budget":200000,"crews":2,"horizon":12}).json()
    assert p["spent"]==160000
    assert [(t["asset_id"],t["start"],t["end"]) for t in p["tasks"]]==[("ROAD-01",0,2),("ELEC-01",2,5)]
    assert p["final"]["available"]==6
    assert p["timeline"][4]["statuses"]["COM-01"]["status"]=="dependent"
    assert p["timeline"][5]["statuses"]["COM-01"]["status"]=="online"
    assert p["deferred"][0]["asset_id"]=="DRAIN-01"
    assert p["ml"]["metrics"]["training_rows"]==4520

def test_budget_changes_plan(client):
    demo(client)
    p=simulate(store.load_reports(),230000,2,12)
    assert p["spent"]==230000 and p["final"]["available"]==7
    assert len(p["tasks"])==3
    for h in range(p["horizon"]):
        assert sum(t["crews"] for t in p["tasks"] if t["start"]<=h<t["end"])<=p["crews"]

def test_zero_budget(client):
    demo(client)
    p=simulate(store.load_reports(),0,2,12)
    assert not p["tasks"] and p["spent"]==0

def test_access_gate(client):
    demo(client)
    r=store.load_reports()
    r["ROAD-01"]["condition"]="unknown"
    p=simulate(r,1000000,4,12)
    assert not p["tasks"]

def test_unconfirmed_outage_is_not_repair(client):
    demo(client)
    r=store.load_reports()
    r["WATER-01"]["outage_cause"]="unknown"
    p=simulate(r,200000,2,12)
    assert p["final"]["statuses"]["WATER-01"]["status"]=="unresolved"
    assert all(t["asset_id"]!="WATER-01" for t in p["tasks"])

def test_report_persistence(client):
    body={"condition":"intact","observed":"offline","outage_cause":"dependency","backup_hours":0,"notes":"No damage","cost":60000,"hours":3,"crews":1}
    res=client.put("/api/report/WATER-01",json=body);assert res.status_code==200
    state=client.get("/api/state").json()
    assert state["reports"]["WATER-01"]["notes"]=="No damage"
    assert state["history"][0]["asset_id"]=="WATER-01"
    assert state["reports"]["WATER-01"]["condition"]=="intact"

def test_validation(client):
    body={"condition":"damaged","observed":"online","cost":0,"hours":1,"crews":1}
    assert client.put("/api/report/ELEC-01",json=body).status_code==422
    assert client.post("/api/plan",json={"budget":-1,"crews":2,"horizon":12}).status_code==422

def test_qr_and_mobile(client):
    r=client.get("/api/qr/ELEC-01",params={"base":"http://192.168.1.10:8002"})
    assert r.status_code==200 and r.content[:8]==b"\x89PNG\r\n\x1a\n"
    assert client.get("/api/qr/ELEC-01",params={"base":"javascript:alert(1)"}).status_code==400
    assert client.get("/report/ELEC-01").status_code==200
    assert client.get("/report/MISSING").status_code==404

def test_page_assets_inline(client):
    r=client.get("/")
    assert r.status_code==200 and "<style>" in r.text and "<script>" in r.text
    assert r.headers["cache-control"]=="no-store, max-age=0"

def test_reset(client):
    demo(client)
    s=client.post("/api/reset").json()
    assert not s["history"] and not any(r["updated"] for r in s["reports"].values())

def register(client,name="New clinic",deps=None,access=None):
    res=client.post("/api/assets",json={"name":name,"kind":"Healthcare","weight":6,"cost":25000,"hours":2,"crews":1,"deps":deps or [],"access":access or []})
    assert res.status_code==201,res.text
    return res.json()

def test_register_and_qr(client):
    demo(client)
    a=register(client,deps=["ELEC-01"],access=["ROAD-01"])
    s=client.get("/api/state").json()
    assert len(s["assets"])==8 and ["ELEC-01",a["id"]] in s["edges"]
    assert s["reports"][a["id"]]["condition"]=="unknown"
    assert client.get("/report/"+a["id"]).status_code==200
    assert client.get("/api/qr/"+a["id"],params={"base":"http://192.168.1.10:8003"}).status_code==200
    assert any(x["id"]==a["id"] for x in store.get_state()["assets"])

def test_unknown_provider(client):
    r=client.post("/api/assets",json={"name":"New station","kind":"Power","weight":5,"cost":100,"hours":2,"crews":1,"deps":["MISSING"]})
    assert r.status_code==400

def test_dynamic_cascade(client):
    demo(client);a=register(client,deps=["ELEC-01"])
    body={"condition":"intact","observed":"offline","outage_cause":"dependency","cost":25000,"hours":2,"crews":1}
    assert client.put("/api/report/"+a["id"],json=body).status_code==200
    p=client.post("/api/plan",json={"budget":200000,"crews":2,"horizon":12}).json()
    assert p["initial"]["statuses"][a["id"]]["status"]=="dependent"
    assert p["final"]["statuses"][a["id"]]["status"]=="online"
    assert p["final"]["available"]==7

def test_completion_and_replan(client):
    s=demo(client)
    budget=200000
    r=client.post("/api/complete/ELEC-01",json={"revision":s["revision"],"budget":budget})
    assert r.status_code==409 # blocked road
    r=client.post("/api/complete/ROAD-01",json={"revision":s["revision"],"budget":budget});assert r.status_code==200
    s=r.json();assert s["completed_spend"]==40000 and s["initial"]["available"]==3
    p=client.post("/api/plan",json={"budget":budget,"crews":2,"horizon":12}).json()
    assert p["budget"]==160000 and p["spent"]==120000 and p["final"]["available"]==6
    r=client.post("/api/complete/ELEC-01",json={"revision":s["revision"],"budget":budget});assert r.status_code==200
    s=r.json();assert s["completed_spend"]==160000 and s["initial"]["available"]==6
    assert s["initial"]["statuses"]["WATER-01"]["status"]=="online"
    assert len(s["completions"])==2
    p=client.post("/api/plan",json={"budget":budget,"crews":2,"horizon":12}).json()
    assert p["budget"]==40000 and p["spent"]==0 and p["tasks"]==[]
    assert client.post("/api/complete/ELEC-01",json={"revision":s["revision"],"budget":budget}).status_code==409

def test_stale_and_budget_completion(client):
    s=demo(client)
    r=client.post("/api/complete/ROAD-01",json={"revision":s["revision"],"budget":10000})
    assert r.status_code==409
    register(client)
    r=client.post("/api/complete/ROAD-01",json={"revision":s["revision"],"budget":200000})
    assert r.status_code==409

def test_strategy_comparison(client):
    demo(client)
    p=client.post("/api/plan",json={"budget":200000,"crews":2,"horizon":12}).json()
    st={s["key"]:s for s in p["strategies"]}
    assert set(st)=={"optimized","low_cost","shortest","none"}
    assert st["optimized"]["service_hours"]>=max(st[k]["service_hours"] for k in ("low_cost","shortest","none"))
    assert st["optimized"]["available"]==6 and st["low_cost"]["available"]==1
    assert st["optimized"]["service_hours"]>st["low_cost"]["service_hours"]
    assert st["optimized"]["service_hours"]==st["shortest"]["service_hours"]

def test_blank_custom_network(client):
    demo(client)
    s=client.post("/api/reset").json()
    assert s["assets"]==[] and s["reports"]=={} and s["completions"]==[]
    assert client.get("/api/state").json()["assets"]==[]
    assert client.get("/report/ELEC-01").status_code==404
    a=register(client,"Custom clinic")
    assert len(client.get("/api/state").json()["assets"])==1
    assert client.put("/api/report/"+a["id"],json={"condition":"damaged","observed":"offline","cost":10000,"hours":1,"crews":1}).status_code==200
    p=client.post("/api/plan",json={"budget":10000,"crews":1,"horizon":4}).json()
    assert p["final"]["available"]==1 and p["spent"]==10000

def test_larger_search():
    assets=[];reports={}
    for i in range(9):
        a={"id":str(i),"name":"Asset "+str(i),"kind":"Other","weight":i+1,"cost":100,"hours":1,"crews":1,"deps":[],"access":[]}
        assets.append(a);reports[a["id"]]=dict(store.empty(a),condition="damaged",observed="offline")
    p=simulate(reports,500,2,4,assets)
    assert p["method"]=="Bounded deterministic priority search"
    assert p["spent"]<=500 and p["final"]["available"]<=5 and p["service_hours"]>=max(x["service_hours"] for x in p["strategies"][1:])

def test_hosted_demo_auth(client,monkeypatch):
    monkeypatch.setenv("RESTOREFIRST_REQUIRE_AUTH","1")
    assert client.get("/health").status_code==200
    assert client.get("/").status_code==503
    monkeypatch.setenv("RESTOREFIRST_DEMO_PASSWORD","test-only-password")
    assert client.get("/").status_code==401
    assert client.post("/api/demo").status_code==401
    assert client.get("/api/state",auth=("judge","incorrect")).status_code==401
    assert client.get("/api/state",auth=("judge","test-only-password")).status_code==200
    assert client.get("/report/ROAD-01",auth=("judge","test-only-password")).status_code==200
    assert client.post("/api/demo",auth=("judge","test-only-password"),headers={"Origin":"https://example.invalid"}).status_code==403

def test_exported_model_matches_fitted():
    from app.predictor import DurationEstimator, ExportedDurationEstimator, DATA, CAUSES
    exported=ExportedDurationEstimator()
    assert len(exported.states)==41
    assert exported.info["training_rows"]==4520
    if DATA.exists():
        fitted=DurationEstimator()
        assert fitted.info==exported.info
        for state in fitted.states:
            for cause in CAUSES:
                for month in range(1,13):
                    assert fitted.predict(state,cause,month)==exported.predict(state,cause,month)
