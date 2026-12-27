"""Exact finite-reference interventional Shapley attribution of calibrated output.

All 2**12 coalitions are evaluated with the actual deployed scorer. The fixed
synthetic reference is explicit and not a population mean or training statistic.
This is model-agnostic SHAP, not the third-party TreeSHAP implementation.
"""
import math
import numpy as np
from .features import FEATURES,vector

REFERENCE=dict(zip(FEATURES,[math.log1p(1000),1.0,0,0,0,0,0,1,1,math.log1p(1000),0,20]))
def explain(scorer,features):
    x=np.array(vector(features),dtype=float)
    ref=np.array(vector(REFERENCE),dtype=float)
    n=len(FEATURES);size=1<<n
    if not np.isfinite(x).all():raise ValueError("Non-finite feature")
    masks=np.arange(size,dtype=np.int64)
    selected=(masks[:,None]&(1<<np.arange(n)))!=0
    samples=np.where(selected,x,ref)
    # Deduplicate identical hybrids (many unchanged features).
    unique,inverse=np.unique(samples,axis=0,return_inverse=True)
    values=np.asarray(scorer.score_rows(unique),dtype=float)[inverse]
    counts=selected.sum(axis=1);weights=np.array([1/(n*math.comb(n-1,k)) for k in range(n)])
    contributions=[]
    for k,name in enumerate(FEATURES):
        absent=masks[~selected[:,k]]
        phi=float(np.sum(weights[counts[absent]]*(values[absent|(1<<k)]-values[absent])))
        contributions.append({"feature":name,"observed":float(x[k]),"reference":float(ref[k]),"contribution":phi})
    base=float(values[0]);prediction=float(values[-1])
    residual=prediction-base-sum(c["contribution"] for c in contributions)
    if not np.isfinite(values).all() or abs(residual)>1e-8:raise RuntimeError("Shapley additivity check failed")
    return {"method":"Exact finite-reference interventional SHAP","model_version":scorer.metrics["model_version"],
            "reference_description":"Fixed fictional routine-payment feature vector, not a representative population mean.",
            "coalitions":size,"unique_model_evaluations":len(unique),"base_probability":base,"prediction":prediction,
            "additivity_residual":residual,"contributions":sorted(contributions,key=lambda c:-abs(c["contribution"])),
            "limitations":["Explains the calibrated synthetic model output, not heuristic risk points.",
                "Feature interactions are averaged over all coalitions relative to the stated reference. Hybrid feature values may be unrealistic; attributions are not causal.",
                "Not real-world fraud probability or evidence of wrongdoing."]}
