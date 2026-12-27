"""Point-in-time feature extraction shared by training and investigation.
No labels or future transactions enter feature values.
"""
from collections import defaultdict,deque
from .synthetic import DAY
import math

FEATURES=("log_amount","amount_ratio","city_mismatch","new_device","new_recipient_30d",
          "count_1h","sum_ratio_1h","count_24h","unique_senders_24h","log_recipient_volume_24h","night","history_count_30d")
def calculate(t,profile,history,recipient_history):
    # profile is a fictional onboarding baseline, not fitted on future history.
    typical=profile["usual_amount"]
    last_hour=[r for r in history if r["timestamp"]>=t["timestamp"]-3600]
    last_day=[r for r in history if r["timestamp"]>=t["timestamp"]-DAY]
    ratio=t["amount"]/typical
    return {
        "log_amount":math.log1p(t["amount"]),
        "amount_ratio":min(ratio,100.0),
        "city_mismatch":int(t["city"]!=profile["home_city"]),
        "new_device":int(t["device"]!=profile["usual_device"]),
        "new_recipient_30d":int(not any(r["recipient_id"]==t["recipient_id"] for r in history)),
        "count_1h":len(last_hour),
        "sum_ratio_1h":min(sum(r["amount"] for r in last_hour)/typical,100.0),
        "count_24h":len(last_day),
        "unique_senders_24h":len({r["account_id"] for r in recipient_history}),
        "log_recipient_volume_24h":math.log1p(sum(r["amount"] for r in recipient_history)),
        "night":int((t["timestamp"]//3600)%24<6),
        "history_count_30d":len(history),
    }
def from_repo(repo,t):
    profile=repo.account(t["account_id"])
    h=repo.account_history(t,30*DAY)
    rh=repo.recipient_history(t,DAY)
    return calculate(t,profile,h,rh),profile,h,rh

def vector(features): return [features[key] for key in FEATURES]

def training_rows(repo):
    """Stream chronological transactions once, excluding curated demo rows."""
    profiles={x["id"]:x for x in repo.all("SELECT * FROM accounts")}
    rows=repo.all("SELECT * FROM transactions WHERE id LIKE 'T%' ORDER BY timestamp,id")
    ah=defaultdict(deque); rh=defaultdict(deque)
    X=[]; y=[]; timestamps=[]
    for t in rows:
        aid=t["account_id"]; rid=t["recipient_id"]; ts=t["timestamp"]
        hist=ah[aid]; recv=rh[rid]
        while hist and hist[0]["timestamp"]<ts-30*DAY:hist.popleft()
        while recv and recv[0]["timestamp"]<ts-DAY:recv.popleft()
        X.append(vector(calculate(t,profiles[aid],hist,recv)))
        y.append(t["synthetic_label"]);timestamps.append(ts)
        hist.append(t);recv.append(t)
    return X,y,timestamps
