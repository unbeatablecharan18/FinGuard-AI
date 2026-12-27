"""Evaluate the frozen model on authorized, compatible labeled feature CSV input.
No retraining, no external data retrieval, no output of individual scores or records.
"""
import argparse,csv,json,sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from finguard.features import FEATURES
from finguard.model import Scorer,evaluate_scores

def evaluate(path,model,source):
    rows=[];labels=[]
    with open(path,encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f)
        if not set(FEATURES)|{"label"} <= set(reader.fieldnames or []):
            raise ValueError("CSV must contain all model feature names and label")
        for row in reader:
            values=[float(row[x]) for x in FEATURES];label=int(row["label"])
            if not np.isfinite(values).all() or label not in (0,1):raise ValueError("Invalid finite feature or label")
            rows.append(values);labels.append(label)
    if len(set(labels))<2:raise ValueError("Evaluation needs both outcome classes")
    scorer=Scorer(model)
    return {"source_user_supplied":source,"records":len(rows),"model":scorer.metrics["model_version"],"threshold":scorer.threshold,
       "metrics":evaluate_scores(np.asarray(labels),scorer.score_rows(rows),scorer.threshold),
       "caution":"Provenance and feature semantics must be independently verified. External calibration and representativeness are not guaranteed."}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("csv",type=Path);p.add_argument("--source",required=True);p.add_argument("--model",type=Path,default=Path("runtime/model-v2.joblib"));a=p.parse_args()
    print(json.dumps(evaluate(a.csv,a.model,a.source),indent=2))
