"""Point-in-time synthetic calibration, expanding-window CV and workload-aware threshold."""
import os
import numpy as np
import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (precision_score,recall_score,f1_score,average_precision_score,
    roc_auc_score,confusion_matrix,brier_score_loss,log_loss)
from .features import FEATURES,training_rows,vector
from .synthetic import SEED

MODEL_VERSION="finguard-rf-calibrated-2.0"
ALERT_BUDGET=.08

def classifier(trees=140):
    return RandomForestClassifier(n_estimators=trees,max_depth=13,min_samples_leaf=5,
        class_weight="balanced_subsample",random_state=SEED,n_jobs=-1)

def calibrated(model,calibrator,X):
    raw=model.predict_proba(X)[:,1]
    p=calibrator.predict_proba(raw.reshape(-1,1))[:,1]
    return np.clip(p,1e-9,1-1e-9)

def evaluate_scores(y,p,threshold):
    labels=p>=threshold
    return {"precision":float(precision_score(y,labels,zero_division=0)),
        "recall":float(recall_score(y,labels,zero_division=0)),
        "f1":float(f1_score(y,labels,zero_division=0)),
        "roc_auc":float(roc_auc_score(y,p)) if len(np.unique(y))>1 else None,
        "average_precision":float(average_precision_score(y,p)) if np.any(y) else None,
        "brier_score":float(brier_score_loss(y,p)),
        "log_loss":float(log_loss(y,p,labels=[0,1])),
        "alert_rate":float(labels.mean()),"alerts":int(labels.sum()),
        "confusion_matrix":confusion_matrix(y,labels,labels=[0,1]).tolist()}

def choose_threshold(y,p,budget=ALERT_BUDGET):
    # Candidates are distinct validation probabilities; test outcomes never used for selection.
    candidates=np.unique(np.r_[p,np.nextafter(float(p.max()),float("inf"))])
    allowed=[float(t) for t in candidates if float((p>=t).mean())<=budget+1e-12]
    if not allowed:raise ValueError("No feasible threshold")
    return max(allowed,key=lambda t:(f1_score(y,p>=t,zero_division=0),precision_score(y,p>=t,zero_division=0),t))

def train(repo,path):
    X,y,times=training_rows(repo)
    X=np.asarray(X,dtype=float);y=np.asarray(y);times=np.asarray(times)
    # Four disjoint chronological partitions: 65% fit, 10% calibrate, 10% threshold, 15% test.
    a,b,c=(times[int(len(times)*p)] for p in (.65,.75,.85))
    tr=times<a;ca=(times>=a)&(times<b);va=(times>=b)&(times<c);te=times>=c
    model=classifier();model.fit(X[tr],y[tr])
    raw_cal=model.predict_proba(X[ca])[:,1]
    calibrator=LogisticRegression(C=10.0,random_state=SEED)
    calibrator.fit(raw_cal.reshape(-1,1),y[ca])
    vp=calibrated(model,calibrator,X[va]);threshold=float(choose_threshold(y[va],vp))
    pred=calibrated(model,calibrator,X[te]);raw=model.predict_proba(X[te])[:,1]
    # Expanding-window CV inside the fit partition only; strictly earlier training timestamps.
    tx=times[tr];folds=[]
    for lo,hi in ((.40,.60),(.60,.80),(.80,1.0)):
        cut=tx[int(len(tx)*lo)];end=tx[int(len(tx)*hi)] if hi<1 else a
        fit=times<cut;hold=(times>=cut)&(times<end)
        cv=classifier(80);cv.fit(X[fit],y[fit])
        cp=cv.predict_proba(X[hold])[:,1]
        folds.append({"train_count":int(fit.sum()),"validation_count":int(hold.sum()),
          "roc_auc":float(roc_auc_score(y[hold],cp)),"average_precision":float(average_precision_score(y[hold],cp))})
    metrics={
        "dataset":"wholly synthetic, chronological holdout; not real-world performance",
        "seed":SEED,"model_version":MODEL_VERSION,"threshold":threshold,
        "threshold_selection":"max validation F1 under an 8% validation alert budget",
        "calibration_method":"held-out sigmoid (logistic regression on raw forest scores)",
        "calibration_scope":"synthetic benchmark only",
        "validation_alert_budget":ALERT_BUDGET,"validation_alert_rate":float((vp>=threshold).mean()),
        "validation_precision":float(precision_score(y[va],vp>=threshold,zero_division=0)),
        "validation_recall":float(recall_score(y[va],vp>=threshold,zero_division=0)),
        "train_count":int(tr.sum()),"calibration_count":int(ca.sum()),"validation_count":int(va.sum()),"test_count":int(te.sum()),
        "test_positive_count":int(y[te].sum()),**evaluate_scores(y[te],pred,threshold),
        "raw_test_brier_score":float(brier_score_loss(y[te],raw)),
        "cv_folds":folds,"cv_mean_roc_auc":float(np.mean([f["roc_auc"] for f in folds])),
        "cv_mean_average_precision":float(np.mean([f["average_precision"] for f in folds])),
        "external_validation":"not performed; authorized compatible non-synthetic features and outcome labels required",
        "feature_names":list(FEATURES),
        "score_warning":"Calibrated on fictional data only; not a real-world fraud probability.",
    }
    artifact={"model":model,"calibrator":calibrator,"threshold":threshold,"feature_names":list(FEATURES),"metrics":metrics}
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(".tmp")
    joblib.dump(artifact,temp);os.replace(temp,path)
    return metrics

class Scorer:
    def __init__(self,path):
        # Load only the server-generated artifact, never uploaded pickle/joblib files.
        artifact=joblib.load(path)
        if artifact["feature_names"]!=list(FEATURES) or artifact["metrics"]["model_version"]!=MODEL_VERSION:
            raise RuntimeError("Feature/model schema mismatch; rebuild the local model")
        self.model=artifact["model"];self.calibrator=artifact["calibrator"];self.threshold=artifact["threshold"];self.metrics=artifact["metrics"]
    def score(self,features):
        return float(calibrated(self.model,self.calibrator,[vector(features)])[0])
    def score_rows(self,rows):
        return calibrated(self.model,self.calibrator,rows)
