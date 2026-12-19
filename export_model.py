"""Export rounded predictions of the fitted duration model without raw records."""
import json
from app.predictor import DurationEstimator, CAUSES, EXPORT

def main():
    m=DurationEstimator()
    table={"states":m.states,"metrics":m.info,"counts":m.counts,
           "predictions":{s:[[m.predict(s,c,month)["estimate_days"] for month in range(1,13)] for c in CAUSES] for s in m.states}}
    EXPORT.write_text(json.dumps(table,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf-8")
    print(f"Exported {len(m.states)*len(CAUSES)*12} model predictions to {EXPORT.name}")
if __name__=="__main__":
    main()
