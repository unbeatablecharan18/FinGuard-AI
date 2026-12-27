"""Read-only investigation tools and typed, auditable observations."""
from dataclasses import dataclass,field
from typing import Any
from .features import from_repo
from .synthetic import DAY

@dataclass
class Context:
    repo: Any
    scorer: Any
    transaction: dict
    observations: dict=field(default_factory=dict)
    feature_cache: tuple|None=None
    def features(self):
        if self.feature_cache is None:self.feature_cache=from_repo(self.repo,self.transaction)
        return self.feature_cache

def evidence(tool,summary,details,signals=(),refs=(),limitations=()):
    return {"id":f"E-{tool}","tool":tool,"summary":summary,"details":details,
            "signals":list(signals),"references":list(dict.fromkeys(refs))[:25],"limitations":list(limitations)}

def signal(code,weight,description):
    return {"code":code,"weight":weight,"description":description}

def model_screen(c):
    f,_,_,_=c.features()
    score=c.scorer.score(f)
    threshold=c.scorer.threshold
    return evidence("model_screen",
        "Model flagged the transaction for investigation." if score>=threshold else "Model did not cross its screening threshold.",
        {"model_score":round(score,8),"screen_threshold":round(threshold,8),"flagged":score>=threshold,
         "model_version":c.scorer.metrics["model_version"], "calibration_scope":"synthetic benchmark only", "recipient_is_account":bool(c.repo.account(c.transaction["recipient_id"])),
         "observed_features":dict(f)},refs=[c.transaction["id"]],
        limitations=["Calibrated on fictional data only; not a real-world fraud probability.",
                     "A model flag is a screening signal, not proof of fraud."])

def behavior_profile(c):
    f,p,h,_=c.features();t=c.transaction
    flags=[]
    ratio=t["amount"]/p["usual_amount"]
    if ratio>=6:flags.append(signal("AMOUNT_DEVIATION",35,"Amount at least 6x the fictional account baseline."))
    elif ratio>=3:flags.append(signal("AMOUNT_DEVIATION",20,"Amount at least 3x the fictional account baseline."))
    if f["new_recipient_30d"] and len(h)>=5:
        flags.append(signal("NEW_RECIPIENT",12,"No payment to this recipient observed in the prior 30 days."))
    same=[r for r in h if r["recipient_id"]==t["recipient_id"]]
    return evidence("behavior_profile",
        f"Amount is {ratio:.2f}x the account baseline; {'recipient observed previously' if same else 'recipient not observed in 30-day history'}.",
        {"account_id":t["account_id"],"amount":t["amount"],"baseline_amount":p["usual_amount"],
         "amount_ratio":round(ratio,4),"history_count_30d":len(h),"previous_payments_to_recipient":len(same)},
        flags,[t["id"]]+[r["id"] for r in same[-4:]],
        ["The account baseline is synthetic onboarding information."]+(["Sparse history: recipient novelty is not scored."] if len(h)<5 else []))

def velocity(c):
    f,p,h,_=c.features();t=c.transaction
    hour=[r for r in h if r["timestamp"]>=t["timestamp"]-3600]
    day=[r for r in h if r["timestamp"]>=t["timestamp"]-DAY]
    combined=sum(r["amount"] for r in hour)+t["amount"]
    flags=[]
    if len(hour)>=4 or combined/p["usual_amount"]>=10 and len(hour)>=2:
        flags.append(signal("TRANSACTION_BURST",32,"Unusually concentrated transaction activity within one hour."))
    elif len(hour)>=2:flags.append(signal("TRANSACTION_BURST",16,"Multiple earlier transactions within one hour."))
    return evidence("velocity",f"{len(hour)} earlier transactions in one hour; {len(day)} in 24 hours.",
        {"prior_1h_count":len(hour),"prior_24h_count":len(day),"prior_1h_amount":round(sum(r["amount"] for r in hour),2),
         "including_current_1h_amount":round(combined,2),"window_end":t["timestamp"]},flags,
        [t["id"]]+[r["id"] for r in hour[-20:]],
        ["Counts are point-in-time and exclude the investigated transaction unless explicitly indicated."])

def device_geo(c):
    f,p,_,_=c.features();t=c.transaction
    flags=[]
    if f["new_device"] and f["city_mismatch"]:
        flags.append(signal("DEVICE_GEO_CHANGE",33,"Both device and city differ from the account baseline."))
    elif f["new_device"]:flags.append(signal("DEVICE_GEO_CHANGE",15,"Device differs from baseline."))
    elif f["city_mismatch"]:flags.append(signal("DEVICE_GEO_CHANGE",10,"City differs from baseline."))
    return evidence("device_geo","Device and location compared with the fictional account baseline.",
        {"observed_device":t["device"],"usual_device":p["usual_device"],"observed_city":t["city"],
         "home_city":p["home_city"],"device_changed":bool(f["new_device"]),"city_changed":bool(f["city_mismatch"])},
        flags,[t["id"]],["City/device change alone can be legitimate; no GPS or actual identity verification."])

def recipient_network(c):
    _,_,_,rh=c.features();t=c.transaction
    distinct={r["account_id"] for r in rh};other=distinct-{t["account_id"]}
    flags=[]
    if len(other)>=5:flags.append(signal("RECIPIENT_FAN_IN",34,"Five or more distinct other accounts paid this recipient in the prior 24 hours."))
    elif len(other)>=3:flags.append(signal("RECIPIENT_FAN_IN",16,"Three or more distinct other accounts paid the same recipient in the prior 24 hours."))
    edges=[{"source":r["account_id"],"target":r["recipient_id"],"amount":r["amount"],"transaction_id":r["id"],"timestamp":r["timestamp"]} for r in rh[-24:]]
    edges.append({"source":t["account_id"],"target":t["recipient_id"],"amount":t["amount"],"transaction_id":t["id"],"timestamp":t["timestamp"]})
    return evidence("recipient_network",f"Recipient received payments from {len(other)} distinct other accounts in the prior 24 hours.",
        {"recipient_id":t["recipient_id"],"prior_distinct_other_accounts":len(other),
         "prior_transaction_count":len(rh),"prior_total_amount":round(sum(r["amount"] for r in rh),2),
         "graph":{"edges":edges,"truncated":len(rh)>24}},flags,[x["transaction_id"] for x in edges],
        ["Shared recipients may be legitimate merchants. Fan-in is a review signal, not proof of collusion.","Graph contains at most 25 edges; aggregate counts use the full window."])

def network_patterns(c):
    """Find time-ordered, bounded directed loops closed by the current transfer."""
    t=c.transaction
    rows=c.repo.all("""SELECT t.id,t.account_id,t.recipient_id,t.timestamp,t.amount FROM transactions t
        JOIN accounts a ON a.id=t.recipient_id WHERE t.timestamp>=? AND
        (t.timestamp<? OR (t.timestamp=? AND t.id<?)) ORDER BY t.timestamp DESC,t.id DESC LIMIT 2001""",
        (t["timestamp"]-DAY,t["timestamp"],t["timestamp"],t["id"]))
    truncated=len(rows)>2000; rows=list(reversed(rows[:2000]))
    by_source={}
    for r in rows:by_source.setdefault(r["account_id"],[]).append(r)
    target=t["account_id"];source=t["recipient_id"]
    paths=[];budget=5000
    def walk(node,previous,visited,path):
        nonlocal budget
        if len(path)>=3 or len(paths)>=8:return
        for r in by_source.get(node,[]):
            budget-=1
            if budget<0:return
            key=(r["timestamp"],r["id"])
            if key<=previous:continue
            nxt=r["recipient_id"]
            if nxt==target:
                paths.append(path+[r])
                if len(paths)>=8:return
            elif nxt not in visited:walk(nxt,key,visited|{nxt},path+[r])
    if source!=target:walk(source,(-1,""),{source},[])
    best=min(paths,key=len) if paths else []
    # Upstream chains into the target sender, followed by the investigated transfer.
    # Distinct accounts only; strict chronological ordering; cap both returned paths and visits.
    by_target={}
    for r in rows:by_target.setdefault(r["recipient_id"],[]).append(r)
    upstream=[];upstream_budget=5000
    for last in reversed(by_target.get(target,[])):
        upstream_budget-=1
        if upstream_budget<0 or len(upstream)>=6:break
        mid=last["account_id"]
        if mid in (target,source):continue
        chain=[last]
        for first in reversed(by_target.get(mid,[])):
            upstream_budget-=1
            if upstream_budget<0:break
            if first["account_id"] in (mid,target,source):continue
            if (first["timestamp"],first["id"])<(last["timestamp"],last["id"]):
                chain=[first,last];break
        upstream.append(chain+[t])
    def edge(r):return {"transaction_id":r["id"],"source":r["account_id"],"target":r["recipient_id"],"timestamp":r["timestamp"],"amount":r["amount"]}
    incoming={r["account_id"] for r in by_target.get(target,[])}
    outgoing={r["recipient_id"] for r in by_source.get(target,[])}
    upstream_refs=[r["id"] for path in upstream for r in path]

    cycle=[source]+[r["recipient_id"] for r in best]+[source] if best else []
    flags=[signal("CIRCULAR_TRANSFER",38,"Observed time-ordered account-to-account loop within 24 hours.")] if best else []
    return evidence("network_patterns",("Observed directed transfer loop: "+" → ".join(cycle)) if best else "No bounded directed loop observed.",
        {"cycle":cycle,"prior_edges":best,"candidate_paths":len(paths),"search_limited":truncated or budget<0 or len(paths)>=8,
         "upstream_paths":[[edge(r) for r in p] for p in upstream],
         "sender_inbound_accounts":len(incoming),"sender_outbound_accounts":len(outgoing),
         "upstream_search_limited":truncated or upstream_budget<0 or len(upstream)>=6,
         "observed_internal_transfers":len(rows)},
        flags,[t["id"]]+[r["id"] for r in best]+upstream_refs,
        ["A loop is a relationship pattern, not proof the same funds moved or fraud occurred. Search bounded to 2,000 internal transfers, three prior hops and 5,000 edge visits.","Upstream paths use up to two prior internal transfers per path, at most six paths and 5,000 visits. They are chronological relationships, not traced funds or independent fraud labels."])

def verify(c):
    """Reference chronology plus bounded consistency checks against source records."""
    t=c.transaction;issues=[];checks=[];checked=0;invalid_tools=set()
    cache={}
    for name,obs in c.observations.items():
        if name=="verify":continue
        def invalid(detail):
            checks.append({"tool":name,"check":detail});invalid_tools.add(name)
        for ref in obs["references"]:
            if ref not in cache:cache[ref]=c.repo.transaction(ref)
            r=cache[ref]
            if r is None or (r["timestamp"],r["id"])>(t["timestamp"],t["id"]):
                issues.append(ref);invalid_tools.add(name)
            checked+=1
        d=obs["details"]
        if name=="behavior_profile" and (d.get("amount")!=t["amount"] or d.get("account_id")!=t["account_id"]):invalid("transaction_amount_or_sender_mismatch")
        if name=="device_geo" and (d.get("observed_device")!=t["device"] or d.get("observed_city")!=t["city"]):invalid("observed_device_or_city_mismatch")
        if name=="recipient_network" and d.get("recipient_id")!=t["recipient_id"]:invalid("recipient_mismatch")
        if name=="model_screen" and d.get("observed_features")!=c.features()[0]:invalid("feature_snapshot_mismatch")
        edge_groups=[]
        if name=="recipient_network":edge_groups=[d.get("graph",{}).get("edges",[])]
        if name=="network_patterns":edge_groups=d.get("upstream_paths",[])
        for edges in edge_groups:
            for edge in edges:
                ref=edge.get("transaction_id");r=cache.get(ref)
                if r is None or edge.get("source")!=r["account_id"] or edge.get("target")!=r["recipient_id"] or edge.get("amount")!=r["amount"] or edge.get("timestamp")!=r["timestamp"]:
                    invalid("transfer_edge_mismatch");break
            if name=="network_patterns" and any(a["target"]!=b["source"] or (a["timestamp"],a["transaction_id"]) >= (b["timestamp"],b["transaction_id"]) for a,b in zip(edges,edges[1:])):
                invalid("path_chronology_or_connectivity_mismatch")
    passed=not issues and not checks
    return evidence("verify",
        "Evidence reference, chronology and selected source consistency checks passed." if passed else "Some evidence references or source consistency checks failed.",
        {"reference_checks":checked,"invalid_references":sorted(set(issues)),"invalid_tools":sorted(invalid_tools),"consistency_issues":checks,"passed":passed},
        refs=[t["id"]],limitations=["Checks source existence, chronology and selected record fields; not external ground truth or all semantic claims."])

TOOLS={"model_screen":model_screen,"behavior_profile":behavior_profile,"velocity":velocity,
       "device_geo":device_geo,"recipient_network":recipient_network,"network_patterns":network_patterns,"verify":verify}
