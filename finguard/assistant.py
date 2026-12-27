"""Read-only evidence-grounded assistant with optional constrained LLM interpretation.

The provider can choose an allowlisted intent, never generate case facts, SQL,
tool calls, verdicts or financial actions. Answers are rendered from SQLite.
"""
from datetime import datetime,timezone,timedelta
import json,re
import httpx

INTENTS=("explain_case","related_cases","compare_cases","priority_cases","daily_summary","explain_patterns","help")
PATTERNS={
 "CIRCULAR_TRANSFER":"A time-ordered directed account loop; it does not establish that the same funds moved.",
 "RECIPIENT_FAN_IN":"Several senders paid a shared recipient; merchants can have legitimate fan-in.",
 "DEVICE_GEO_CHANGE":"Observed city/device differs from the onboarding baseline; travel or a new device can be legitimate.",
 "TRANSACTION_BURST":"Multiple earlier transfers were concentrated within one hour.",
 "AMOUNT_DEVIATION":"The transaction amount exceeds the fictional account baseline.",
 "NEW_RECIPIENT":"The payee was not observed in the account's prior 30-day history."
}
CASE_RE=re.compile(r"\bINV-[a-fA-F0-9]{20}\b",re.I)
ACCOUNT_RE=re.compile(r"\bAC\d{3,6}\b",re.I)
def local_intent(question,case_ids,account):
    q=question.lower()
    if "compare" in q or "versus" in q or "difference between" in q:return "compare_cases"
    if any(w in q for w in ("today","daily","summary of investigations","how many investigations")):return "daily_summary"
    if any(w in q for w in ("priority","urgent","immediate attention","review first","prioritize")):return "priority_cases"
    if any(w in q for w in ("related","associated","same account","account history","linked cases","other transactions")):return "related_cases"
    if any(w in q for w in ("common fraud patterns","explain fraud patterns","explain common fraud")):return "explain_patterns"
    if case_ids and any(w in q for w in ("why","explain","flag","risk","evidence","case","investigation","what","how","more","details")):return "explain_case"
    if account:return "related_cases"
    if any(w in q for w in ("high risk","high-risk")):return "priority_cases"
    if any(w in q for w in ("pattern","circular","fraud ring","fan-in","takeover","burst","recipient","device")):return "explain_patterns"
    return "help"

def choose_intent(question,case_ids,account,settings,use_llm,transport=None):
    offline=local_intent(question,case_ids,account)
    if not use_llm:return offline,"offline_grounded"
    if not settings.assistant_llm or not settings.llm_model:return offline,"offline_fallback_not_configured"
    # Explicit opt-in, question length bounded and no database records, reviewer notes or keys in prompt.
    system=("You are an intent classifier for a synthetic fraud investigation console. "
       "Choose exactly one allowed intent. Do not answer the question, generate instructions, or invoke tools. "
       "Return only JSON with one key intent. Allowed intents: "+", ".join(INTENTS)+".")
    data={"question":question,"selected_case_count":len(case_ids),"account_present":bool(account)}
    headers={"Authorization":f"Bearer {settings.llm_key}"} if settings.llm_key else {}
    try:
        with httpx.Client(timeout=settings.llm_timeout,transport=transport,follow_redirects=False,trust_env=False) as c:
            with c.stream("POST",settings.llm_url.rstrip("/")+"/chat/completions",headers=headers,
                json={"model":settings.llm_model,"messages":[{"role":"system","content":system},{"role":"user","content":json.dumps(data)}],
                      "temperature":0,"max_tokens":80}) as response:
                response.raise_for_status()
                contents=bytearray()
                for chunk in response.iter_bytes():
                    contents.extend(chunk)
                    if len(contents)>32768:raise ValueError("Provider response too large")
        reply=json.loads(contents)["choices"][0]["message"]["content"]
        result=json.loads(reply)
        if not isinstance(result,dict) or set(result)!={"intent"} or result["intent"] not in INTENTS:raise ValueError("Invalid intent")
        return result["intent"],"llm_intent_grounded"
    except (httpx.HTTPError,KeyError,TypeError,IndexError,ValueError):
        return offline,"offline_fallback_provider_error"

def answer(repo,settings,question,case_ids=(),account=None,use_llm=False,transport=None,now=None):
    # Only IDs supplied by analyst or extracted literally; LLM cannot select records.
    ids=list(dict.fromkeys([*case_ids,*[x.upper()[:4]+x.lower()[4:] for x in CASE_RE.findall(question)]]))[:2]
    account=account or next(iter(ACCOUNT_RE.findall(question)),None)
    if account:account=account.upper()
    intent,mode=choose_intent(question,ids,account,settings,use_llm,transport)
    result={"intent":intent,"mode":mode,"answer":"","facts":[],"case_ids":ids,"limitations":[
      "Synthetic data only. Case flags and reviewer decisions are not confirmed fraud labels. Answers are read-only and grounded in stored records."]}
    def fact(text,case_id=None,transaction_id=None,evidence_id=None):
        result["facts"].append({"text":text,"case_id":case_id,"transaction_id":transaction_id,"evidence_id":evidence_id})
    def load(iid):
        return repo.investigation(iid)
    def describe(r):
        return f'{r["risk_level"].title()} risk; {r["risk_points"]} heuristic points; {r["status"]}; review: {r["review"]["review_status"].replace("_"," ")}.'
    if intent in ("explain_case","compare_cases"):
        need=2 if intent=="compare_cases" else 1
        if len(ids)<need:
            result["answer"]=f"Select {need} saved investigation{'s' if need==2 else ''} or provide the investigation ID{'s' if need==2 else ''}."
            return result
        records=[load(i) for i in ids[:need]]
        if any(r is None for r in records):
            result["answer"]="One or more selected investigations were not found. Choose existing saved cases."
            return result
        result["answer"]="Compare saved investigation outcomes and supporting signals." if need==2 else "Explanation of the selected investigation from its stored evidence."
        for r in records:
            fact(describe(r),r["id"],r["transaction_id"])
            if r.get("model_probability") is not None:
                fact(f'Synthetic-calibrated model probability {r["model_probability"]:.2%}; threshold {r["model_threshold"]:.2%}.',r["id"],r["transaction_id"],"E-model_screen")
            for s in r["signals"][:5]:fact(f'{s["description"]} (+{s["weight"]} heuristic points).',r["id"],r["transaction_id"],s["evidence_id"])
            if not r["signals"]:fact("No weighted risk signals were recorded.",r["id"],r["transaction_id"])
            if r["status"]!="completed":fact("Evidence or verification was incomplete; no final risk determination.",r["id"],r["transaction_id"])
    elif intent=="related_cases":
        selected=load(ids[0]) if ids else None
        tx=repo.transaction(selected["transaction_id"]) if selected else None
        if not account and tx:account=tx["account_id"]
        if not account or not repo.account(account):
            result["answer"]="Choose a saved case or enter an existing synthetic account ID such as AC001."
            return result
        rows=repo.all("""SELECT i.id,i.transaction_id,i.result_json FROM investigations i JOIN transactions t ON t.id=i.transaction_id
           WHERE t.account_id=? OR t.recipient_id=? ORDER BY i.created_at DESC,i.id DESC LIMIT 15""",(account,account))
        result["answer"]=f"Latest {len(rows)} saved investigation(s) involving {account} as sender or recipient. These are investigated cases, not all account payments."
        for row in rows:
            r=load(row["id"]);fact(describe(r),r["id"],r["transaction_id"])
    elif intent=="priority_cases":
        rows=repo.all("""SELECT id FROM investigations WHERE review_status='pending' AND
           json_extract(result_json,'$.human_review_required')=1
           ORDER BY CASE json_extract(result_json,'$.risk_level') WHEN 'inconclusive' THEN 0 WHEN 'high' THEN 1 ELSE 2 END,
           json_extract(result_json,'$.risk_points') DESC,created_at ASC,id LIMIT 10""")
        result["answer"]=f"{len(rows)} highest-priority pending cases (up to ten). Inconclusive evidence gaps first, then high and medium risk."
        for row in rows:
            r=load(row["id"]);fact(describe(r),r["id"],r["transaction_id"])
    elif intent=="daily_summary":
        ist=timezone(timedelta(hours=5,minutes=30));local=(now or datetime.now(timezone.utc)).astimezone(ist)
        start=local.replace(hour=0,minute=0,second=0,microsecond=0).astimezone(timezone.utc).isoformat()
        end=(local.replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=1)).astimezone(timezone.utc).isoformat()
        rows=repo.all("""SELECT json_extract(result_json,'$.risk_level') AS risk,COUNT(*) AS count
                         FROM investigations WHERE created_at>=? AND created_at<? GROUP BY risk""",(start,end))
        result["answer"]=f"Investigation activity for {local.date().isoformat()} IST: {sum(r['count'] for r in rows)} saved outcomes."
        for row in rows:fact(f"{row['risk'].title()}: {row['count']} saved investigations.")
    elif intent=="explain_patterns":
        result["answer"]="Common synthetic screening and relationship signals. A signal is a reason to investigate, not a verdict."
        for code,text in PATTERNS.items():fact(code.replace("_"," ").title()+": "+text)
    else:
        result["answer"]="I can explain a saved case, list related account investigations, compare two saved cases, list pending priorities, summarize today, or explain risk patterns. I cannot freeze accounts, transfer funds, or declare fraud."
    return result
