# Model card: finguard-rf-calibrated-2.0

**Purpose:** prioritize fictional transaction investigations. Never a real fraud decision engine.

**Model:** 140-tree Random Forest, constrained depth and balanced class weights, followed by held-out sigmoid calibration (logistic regression on the forest's raw screening probabilities). Calibrated probabilities measure the generator's fictional outcomes only. Risk points remain independently computed heuristic weights.

**Data:** 90 fictional accounts and 15,554 labeled generated transactions, plus 18 showcase/support records excluded from model evaluation. The 12 features use prior history only, with a fictional onboarding baseline. See finguard/features.py for precise definitions and feature order.

**Evaluation:** disjoint chronological fit/calibration/threshold/test partitions (65/10/10/15%). Threshold selection maximizes validation F1 under an 8% validation alert budget; the final test set is never used for selection. Three expanding-window CV folds within the fit partition use an 80-tree forest to estimate ranking performance across time. The calibrated final model is evaluated on the untouched holdout.

| Metric | Phase 2 | Phase 3 |
|---|---:|---:|
| Precision | 43.36% | 63.52% |
| Recall | 91.18% | 74.26% |
| ROC-AUC | 97.38% | 97.39% |
| F1 | 58.77% | 68.47% |
| Alerts | 286 | 159 |
| False positives | 162 | 58 |

Same final synthetic holdout (2,334 rows, 136 positive); the training/calibration partitions and threshold objective changed. The model flags 101/136 synthetic positives versus 124/136 previously: fewer analyst alerts come at the cost of more missed positive examples. The new test alert rate is 6.81%; validation alert rate 7.72%; test Brier score 0.02167 compared with 0.03728 before applying calibration to the same fitted forest. Mean three-fold CV AUC 0.95677. These measurements are not claims about real customers.

## External evaluation
No authorized compatible non-synthetic labeled data has been supplied, so **real-world validation remains pending**. An external evaluator is provided:
```sh
python scripts/evaluate_external.py /path/to/authorized_features.csv --source "dataset provenance and collection period"
```
The CSV must have numeric columns in the feature schema from finguard/features.py and a binary label column; all features must be point-in-time, with the same semantic definitions and scales including currency normalization and UTC night calculation. The evaluator uses the frozen model and threshold; does not retrain on the supplied dataset, upload it, or output individual records. Only compatible, legitimately authorized and de-identified features should be used. Its test fixture is synthetic; it does not establish external validity. A real evaluation requires leakage checks, class balance, representative data, calibration plots, governance and domain expertise.

**Limitations:** no real-world calibration, fairness validation, drift measurement, identity verification or real payment integration. Do not deploy for financial enforcement.

## Phase 4 explanation
The trained Random Forest, sigmoid calibration, features and threshold are unchanged. Exact finite-reference interventional Shapley attributions decompose the actual calibrated output using all 4,096 feature coalitions relative to a fixed fictional routine-payment reference. It is not TreeSHAP, a population-average background, a causal explanation, or real-world fraud performance. See docs/phase4.md.
