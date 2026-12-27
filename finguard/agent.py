"""Adaptive agent: observe, select, act, verify, summarize. No write/action tools."""
from datetime import datetime,timezone
from uuid import uuid4
from time import monotonic
from collections import Counter
import sqlite3
from .tools import Context,TOOLS
from .planner import PolicyPlanner,LLMPlanner

def utc_now():return datetime.now(timezone.utc).isoformat()

from .workers import WORKERS
class CancelledInvestigation(Exception):pass

def investigate(repo,scorer,transaction,settings,planner=None,toolset=None,event_sink=None,cancel_event=None):
    def check_cancel():
        if cancel_event is not None and cancel_event.is_set():raise CancelledInvestigation()
    check_cancel()
    planner=planner or (LLMPlanner(settings) if settings.planner=="llm" else PolicyPlanner())
    toolset=TOOLS if toolset is None else toolset
    context=Context(repo,scorer,transaction)
    trace=[];failed={};attempts=Counter();recoveries=[];retry_queue=[];memory_error=False
    start=monotonic();started_at=utc_now()
    try:memory=repo.related_memory(transaction,started_at)
    except (sqlite3.Error,AttributeError):memory=[];memory_error=True
    requests=sorted({m["requested_tool"] for m in memory if m["feedback"]=="needs_more_evidence" and m["requested_tool"] in ("velocity","device_geo","recipient_network","network_patterns")})
    # Only request internal-network tools for an actual account recipient.
    if "network_patterns" in requests and not repo.account(transaction["recipient_id"]):requests.remove("network_patterns")
    def eligible_now():
        normal=planner.eligible(context.observations,failed)
        if normal!=["verify"]:return normal
        return [tool for tool in requests if tool not in context.observations and tool not in failed] or normal

    for step in range(1,settings.max_steps+1):
        check_cancel()
        if retry_queue:
            selected=retry_queue.pop(0);eligible=[selected];mode="supervisor_recovery"
        else:
            eligible=eligible_now()
            if not eligible:break
            selected,mode=planner.choose(eligible,context.observations)
        # Never allow planner output to expand the allowlist.
        if selected not in eligible or selected not in TOOLS:
            selected=eligible[0];mode="policy_fallback_invalid_selection"
        check_cancel()
        if selected=="verify" and attempts[selected]:mode="supervisor_recovery"
        attempts[selected]+=1
        if mode=="supervisor_recovery":reason="Bounded recovery: rerun a transient failure or refresh evidence that failed verification."
        elif selected in requests and selected not in planner.eligible(context.observations,failed):
            reason="Previously reviewed related case requested this additional check; collect current evidence, not a past verdict."
            mode="memory_followup"
        else:reason=planner.reason(selected,context.observations)
        event={"attempt":attempts[selected],"step":step,"agent":WORKERS[selected].name,"tool":selected,"planner":mode,"reason":reason,
               "eligible_tools":eligible,"started_at":utc_now()}
        if event_sink:
            event_sink("tool_started", {**event, "status":"running"})
        tool_start=monotonic()
        observation=None
        try:
            observation=WORKERS[selected].execute(selected,toolset,context)
            context.observations[selected]=observation
            failed.pop(selected,None)
            if selected=="verify" and not observation["details"].get("passed"):
                invalid=set(observation["details"].get("invalid_references",[]))
                invalid_reported=set(observation["details"].get("invalid_tools",[]))
                invalid_tools=[k for k,v in context.observations.items() if k!="verify" and (k in invalid_reported or invalid.intersection(v["references"])) and attempts[k]==1]
                # Re-check only if all implicated tools and final verification fit the remaining budget.
                if invalid_tools and attempts["verify"]==1 and step+len(invalid_tools)+1<=settings.max_steps:
                    retry_queue.extend(invalid_tools)
                    recoveries.append({"tool":"verify","reason":"invalid_evidence_references" if invalid else "inconsistent_evidence","status":"scheduled","step":step,"refresh_tools":invalid_tools})
                    for k in invalid_tools:context.observations.pop(k,None)
                    context.observations.pop("verify",None)
            event.update(status="completed",evidence_id=observation["id"],summary=observation["summary"])
        except Exception as exc:
            # Deliberately avoid leaking exception messages and any source data.
            failed[selected]=type(exc).__name__
            if isinstance(exc,(TimeoutError,ConnectionError,sqlite3.OperationalError)) and attempts[selected]==1 and step<settings.max_steps:
                retry_queue.append(selected)
                recoveries.append({"tool":selected,"reason":"transient_tool_failure","status":"scheduled","step":step})
            event.update(status="failed",error_type=type(exc).__name__,summary="Tool could not produce evidence.")
        event["duration_ms"]=round((monotonic()-tool_start)*1000,2)
        event["finished_at"]=utc_now()
        trace.append(event)
        if event_sink:
            event_sink("tool_finished", {"trace":dict(event),"evidence":observation if event["status"]=="completed" else None})
    check_cancel()
    pending=list(dict.fromkeys(retry_queue+eligible_now()))
    verification=context.observations.get("verify",{}).get("details",{})
    complete=not failed and not pending and verification.get("passed",False)
    signals={}
    for obs in context.observations.values():
        for s in obs["signals"]:
            key=s["code"]
            if key not in signals or s["weight"]>signals[key]["weight"]:
                signals[key]={**s,"evidence_id":obs["id"]}
    score=min(100,sum(s["weight"] for s in signals.values()))
    model=context.observations.get("model_screen",{}).get("details",{})
    flagged=model.get("flagged",False)
    if not complete:
        status="incomplete"
        risk="inconclusive"
        recommendation="request_additional_evidence"
    elif score>=50 or score>=32 and flagged:
        status="completed";risk="high";recommendation="prioritize_human_review"
    elif score>=20 or flagged:
        status="completed";risk="medium";recommendation="human_review"
    else:
        status="completed";risk="low";recommendation="monitor"
    limitations=["Fictional dataset and synthetic-only model evaluation; not suitable for real financial decisions.",
                 "Risk points are heuristic weights; model probability is calibrated on fictional data only.",
                 "No account freezing, payment blocking, money movement or customer-facing enforcement is performed.",
                 "A suspicious pattern does not establish fraud; final determinations require authorized human review."]
    if memory_error:limitations.append("Prior-case memory was unavailable; current checks were used.")
    if memory:limitations.append("Prior reviewed cases are contextual only. Feedback may request extra checks, never assign risk points or retrain the model.")
    if not complete:limitations.append("Some planned evidence was unavailable or verification was incomplete; no conclusive risk level was assigned.")
    if context.observations.get("behavior_profile",{}).get("details",{}).get("history_count_30d",0)<5:
        limitations.append("Limited account history reduces interpretation strength.")
    return {
        "id":"INV-"+uuid4().hex[:20],"transaction_id":transaction["id"],"created_at":utc_now(),
        "dataset":"synthetic_demo","status":status,"risk_level":risk,"risk_points":score,
        "recommendation":recommendation,"human_review_required":risk!="low",
        "model_score":model.get("model_score"),"model_probability":model.get("model_score"),"calibration_scope":model.get("calibration_scope"),"agent_roles":sorted({s["agent"] for s in trace}),"model_threshold":model.get("screen_threshold"),
        "model_flagged":model.get("flagged"),"signals":sorted(signals.values(),key=lambda s:(-s["weight"],s["code"])),
        "evidence":list(context.observations.values()),"trace":trace,"failed_tools":failed,
        "memory":{"cases":memory,"requested_tools":requests,"unavailable":memory_error},
        "recoveries":recoveries,"recovery_attempts":sum(v-1 for v in attempts.values()),
        "feedback":None,
        "pending_tools":pending,"verified":bool(verification.get("passed",False)),
        "planner_requested":settings.planner,"planner_used":sorted({s["planner"] for s in trace}),
        "limitations":limitations,"elapsed_ms":round((monotonic()-start)*1000,2),
        "review":{"review_status":"pending","review_note":None,"reviewed_at":None},
    }
