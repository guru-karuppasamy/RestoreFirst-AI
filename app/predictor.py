"""Supervised flood-event duration estimation using IFI historical labels.
Not a live forecast or an infrastructure repair-duration prediction.
"""
from pathlib import Path
from datetime import datetime
from statistics import median
from functools import lru_cache
import csv, math, json
import numpy as np
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.preprocessing import OneHotEncoder
from sklearn.metrics import mean_absolute_error

DATA=Path(__file__).resolve().parents[1]/"data/historical/India_Flood_Inventory_v3.csv"
EXPORT=Path(__file__).resolve().parents[1]/"data/model_predictions.json"
CAUSES=["Heavy rain","Flash flood","Storm / cyclone","River overflow / flood","Landslide","Other / unknown"]
def category(value):
    v=(value or "").lower()
    if "flash" in v or "cloud burst" in v or "cloudburst" in v:return "Flash flood"
    if "cyclon" in v or "storm" in v:return "Storm / cyclone"
    if "rain" in v:return "Heavy rain"
    if "landslide" in v:return "Landslide"
    if "flood" in v or "river" in v:return "River overflow / flood"
    return "Other / unknown"

def records():
    rows=[]
    with DATA.open(encoding="utf-8-sig",newline="") as f:
        for r in csv.DictReader(f):
            try:
                start=datetime.strptime(r["Start Date"],"%d-%m-%Y %H:%M")
                y=float(r["Duration(Days)"])
                if not (math.isfinite(y) and y>=1):continue
                state=r["State"].strip()
                if not state or "," in state:continue # exclude ambiguous multi-state rows
                rows.append((start.year,state,category(r["Main Cause"]),str(start.month),y))
            except (ValueError,TypeError):continue
    return rows

class DurationEstimator:
    def __init__(self):
        rows=records()
        train=[r for r in rows if r[0]<=2019]
        test=[r for r in rows if r[0]>=2020]
        self.states=sorted({r[1] for r in rows})
        self.encoder=OneHotEncoder(handle_unknown="ignore",sparse_output=False)
        X=self.encoder.fit_transform([[r[1],r[2],r[3]] for r in train])
        y=np.array([r[4] for r in train])
        tx=self.encoder.transform([[r[1],r[2],r[3]] for r in test]);ty=np.array([r[4] for r in test])
        # Supervised median regression minimizes absolute error; log transform
        # compresses the long-tailed durations while preserving median meaning.
        self.model=GradientBoostingRegressor(loss="quantile",alpha=.5,random_state=42,n_estimators=85,max_depth=3,min_samples_leaf=20)
        self.model.fit(X,np.log1p(y))
        pred=np.maximum(1,np.expm1(self.model.predict(tx)))
        base=np.full(len(ty),float(median(y)))
        mae=float(mean_absolute_error(ty,pred)); baseline=float(mean_absolute_error(ty,base))
        self.info={"algorithm":"Gradient boosting median regression","training_rows":len(train),"holdout_rows":len(test),"holdout_period":"2020–2023","training_period":"1967–2019","holdout_mae_days":round(mae,2),"baseline_mae_days":round(baseline,2),"beats_baseline":mae<baseline,"target":"Historical total flood event duration (days)","predictors":["State","Cause category","Onset month"],"source":"IIT Delhi IFI-Impacts v3","no_live_forecast":True}
        self.counts={s:sum(r[1]==s for r in train) for s in self.states}
        # Holdout error describes historical error, not calibrated interval.
    def predict(self,state,cause,month):
        if state not in self.states:raise ValueError("Select a known state.")
        p=max(1.,float(np.expm1(self.model.predict(self.encoder.transform([[state,cause,str(month)]]))[0])))
        return {"estimate_days":round(p,1),"state_training_rows":self.counts.get(state,0),"metrics":self.info,
                "interpretation":"Historical event-duration estimate. Not a weather forecast, repair time, or live disaster assessment. Missing current hydrology and asset-damage labels prevent operational use."}

class ExportedDurationEstimator:
    """Exact rounded predictions of the fitted model for its finite input domain."""
    def __init__(self):
        table=json.loads(EXPORT.read_text(encoding="utf-8"))
        self.states=table["states"]
        self.info=table["metrics"]
        self.counts=table["counts"]
        self.predictions=table["predictions"]
    def predict(self,state,cause,month):
        if state not in self.states:raise ValueError("Select a known state.")
        return {"estimate_days":self.predictions[state][CAUSES.index(cause)][month-1],
                "state_training_rows":self.counts.get(state,0),"metrics":self.info,
                "interpretation":"Historical event-duration estimate. Not a weather forecast, repair time, or live disaster assessment. Missing current hydrology and asset-damage labels prevent operational use."}

@lru_cache(maxsize=1)
def estimator():
    return DurationEstimator() if DATA.exists() else ExportedDurationEstimator()
