"""Train/evaluate the historical duration model and print reproducible metrics."""
import json
from app.predictor import DurationEstimator
if __name__=="__main__":
    print(json.dumps(DurationEstimator().info,indent=2))
