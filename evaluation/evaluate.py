"""Reproduce 5 deterministic synthetic scenarios using unmodified RestoreFirst V4.
Run: python evaluate.py --project PATH_TO_RestoreFirst_V4
Outputs CSV and JSON in --out (defaults to script directory).
"""
import argparse, csv, copy, hashlib, json, sys
from pathlib import Path
from collections import Counter

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--project", required=True, type=Path, help="Extracted RestoreFirst_V4 directory containing app/")
parser.add_argument("--out",type=Path,default=Path(__file__).resolve().parent)
args=parser.parse_args()
project=args.project.resolve()
sys.path.insert(0,str(project))
from app.catalog import ASSETS, DEMO
from app.engine import NetworkModel, simulate, AVAILABLE
import networkx

base={}
for a in ASSETS:
    condition,observed,backup,notes=DEMO[a["id"]]
    base[a["id"]]=dict(asset_id=a["id"], condition=condition, observed=observed,
        backup_hours=backup, outage_cause="dependency" if condition=="intact" and observed=="offline" else "unknown",
        notes=notes, cost=a["cost"],hours=a["hours"],crews=a["crews"])

CASES=[
 dict(id="TC01",name="Standard flood",budget=200000,crews=2,horizon=12,changes={},
      purpose="Verify road access before power repair, and recovery of undamaged dependent assets."),
 dict(id="TC02",name="Limited budget",budget=110000,crews=2,horizon=12,changes={},
      purpose="Check whether the planner avoids paying for a repaired pump that remains unavailable without power."),
 dict(id="TC03",name="Multiple damaged assets",budget=220000,crews=2,horizon=12,
      changes={"WATER-01":{"condition":"damaged","observed":"offline","outage_cause":"unknown","notes":"Additional confirmed pump damage in this fictional exercise.","hours":2},
               "ELEC-01":{"hours":6},"DRAIN-01":{"hours":2}},
      purpose="Test an expensive, longer-duration upstream repair against shorter, cheaper downstream work."),
 dict(id="TC04",name="One repair team",budget=230000,crews=1,horizon=12,changes={},
      purpose="Check serial scheduling and full restoration with sufficient budget but limited crews."),
 dict(id="TC05",name="Inaccessible locations",budget=230000,crews=2,horizon=12,
      changes={"ROAD-01":{"hours":14,"notes":"Confirmed blockage, fictional clearance requires 14 hours."}},
      purpose="Check that the planner does not schedule work beyond the horizon or through blocked access.")
]

model=NetworkModel(ASSETS)
total_weight=model.total_weight
detail=[]; rows=[]
for case in CASES:
    r=copy.deepcopy(base)
    for asset,change in case["changes"].items():
        r[asset].update(change)
    p=simulate(r,case["budget"],case["crews"],case["horizon"],copy.deepcopy(ASSETS))
    # Independent constraint and objective checks using returned schedule.
    tasks=p["tasks"]; comps={t["asset_id"]:t["end"] for t in tasks}; prepared=model.prepare(r)
    assert len(comps)==len(tasks)
    assert sum(t["cost"] for t in tasks)==p["spent"]<=case["budget"]
    for t in tasks:
        aid=t["asset_id"]
        assert r[aid]["condition"] in {"damaged","blocked"}
        assert t["cost"]==r[aid]["cost"] and t["crews"]==r[aid]["crews"]
        assert 0<=t["start"]<t["end"]<=case["horizon"]
        assert t["end"]-t["start"]==r[aid]["hours"]
        for h in range(t["start"],t["end"]):
            ss=model.statuses(prepared,comps,h)
            assert all(ss[k]["status"] in AVAILABLE for k in model.by_id[aid]["access"])
    for h in range(case["horizon"]):
        assert sum(t["crews"] for t in tasks if t["start"]<=h<t["end"])<=case["crews"]
    # Score equals the integral of hourly available criticality weights,
    # not a percent or predicted lives saved.
    assert sum(s["weight"] for s in p["timeline"][:-1])==p["service_hours"]
    assert p["service_hours"]>=max(s["service_hours"] for s in p["strategies"][1:])
    assert p["final"]["available"]==sum(v["status"] in AVAILABLE for v in p["final"]["statuses"].values())
    # Cross-check no strategy exceeds its cost/time budget and bounds.
    for s in p["strategies"]:
        assert 0<=s["spent"]<=case["budget"]
        assert 0<=s["completion"]<=case["horizon"]
        assert 0<=s["service_hours"]<=total_weight*case["horizon"]
        assert 0<=s["available"]<=len(ASSETS)
        # coverage is rounded to 0.1%, so compare integer score with tolerance.
        approx=sum(v["coverage"] for v in s["timeline"][:-1])*total_weight/100
        assert abs(s["service_hours"]-approx)<=0.05*total_weight*case["horizon"]/100+1e-9
        rows.append(dict(case_id=case["id"],scenario=case["name"],budget_inr=case["budget"],teams=case["crews"],
                         horizon_h=case["horizon"],strategy=s["label"],weighted_service_hours=s["service_hours"],
                         available_at_horizon=s["available"],total_assets=len(ASSETS),weighted_coverage_pct=s["coverage"],
                         repair_cost_inr=s["spent"],remaining_inr=case["budget"]-s["spent"],
                         last_repair_completion_h=s["completion"] if s["tasks"] else "",
                         scheduled_tasks=len(s["tasks"]),repair_sequence=" | ".join(s["tasks"])))
    d=dict(scenario=case,reports=r,result=p,validation="PASS")
    detail.append(d)
    print(case["id"],case["name"],"|",[(s["key"],s["service_hours"],s["available"],s["spent"],s["completion"]) for s in p["strategies"]])

# Scenario-specific semantic checks (not chosen to guarantee improvement).
p0,p1,p2,p3,p4=[d["result"] for d in detail]
assert p0["initial"]["available"]==2 and p0["final"]["available"]==6 and p0["spent"]==160000
assert [(t["asset_id"],t["start"],t["end"]) for t in p0["tasks"]]==[("ROAD-01",0,2),("ELEC-01",2,5)]
assert p0["timeline"][4]["statuses"]["COM-01"]["status"]=="dependent"
assert p1["spent"]<=110000 and p1["final"]["statuses"]["ELEC-01"]["status"]=="damaged"
assert p2["final"]["statuses"]["WATER-01"]["status"] in AVAILABLE
assert p3["final"]["available"]==7 and p3["completion"]==9
assert p4["tasks"]==[] and p4["spent"]==0 and p4["final"]["available"]==0

args.out.mkdir(parents=True,exist_ok=True)
with (args.out/"strategy_results.csv").open("w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
payload=dict(method="Actual unmodified RestoreFirst V4 engine",version={"python":sys.version.split()[0],
        "networkx":networkx.__version__,"engine_sha256":hashlib.sha256((project/"app"/"engine.py").read_bytes()).hexdigest(),
        "catalog_sha256":hashlib.sha256((project/"app"/"catalog.py").read_bytes()).hexdigest()},
        total_asset_weight=total_weight,assets=ASSETS,scenarios=detail,
        scope="Five synthetic cases. Not a real-world accuracy or disaster outcome study.")
(args.out/"experiment_details.json").write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8")
print("PASS: five scenario-specific checks and all budget, access, crew, horizon, and objective checks.")
