"""Local demo API. Production public deployment requires an authentication layer."""
from contextlib import asynccontextmanager
from datetime import datetime,timezone
from typing import Literal
from uuid import uuid4
from pathlib import Path as FilePath
from queue import Queue,Empty
from threading import Thread,BoundedSemaphore,Event,Lock
import asyncio,hmac,re
from time import monotonic
import json
import logging
from fastapi import FastAPI,HTTPException,Query,Path,Request,Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse,RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field,ConfigDict
from .config import Settings
from .bootstrap import initialize
from .model import Scorer
from .synthetic import DEMO_IDS,CITIES
from .agent import investigate,utc_now,CancelledInvestigation
from .security import Security,Safeguards,COOKIE
from .simulator import tick
from .report import report_pdf
from .assistant import answer as assistant_answer
from .explain import explain as shap_explain

IDENT=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"
logger=logging.getLogger("finguard.api")
class TransactionRequest(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    account_id:str=Field(pattern=IDENT)
    recipient_id:str=Field(pattern=IDENT)
    amount:float=Field(gt=0,le=10_000_000,allow_inf_nan=False)
    city:Literal["Hyderabad","Mumbai","Delhi","Bengaluru","Pune","Chennai","Kolkata"]
    device:str=Field(pattern=IDENT)
    channel:Literal["upi","mobile","web"]="upi"

class InvestigationRequest(BaseModel):
    model_config=ConfigDict(extra="forbid")
    transaction_id:str=Field(pattern=IDENT)

class ReviewRequest(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    status:Literal["reviewed_no_action","escalated_for_manual_investigation"]
    note:str=Field(min_length=3,max_length=500)

class LoginRequest(BaseModel):
    role:Literal["analyst","viewer"]
    password:str=Field(max_length=256)
class SimulatorRequest(BaseModel):
    pattern:Literal["mixed","routine","takeover","burst","shared","cycle"]="mixed"

class FeedbackRequest(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    category:Literal["helpful","needs_more_evidence","incorrect_signal"]
    requested_tool:Literal["velocity","device_geo","recipient_network","network_patterns"]|None=None
    note:str=Field(min_length=3,max_length=500)

class AssistantRequest(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    question:str=Field(min_length=3,max_length=500)
    case_ids:list[str]=Field(default_factory=list,max_length=2)
    account_id:str|None=Field(default=None,pattern=IDENT)
    use_llm:bool=False

def create_app(settings=None):
    settings=settings or Settings.from_env()
    security=Security(settings)
    if settings.planner not in {"policy","llm"}:raise ValueError("FINGUARD_PLANNER must be policy or llm")
    @asynccontextmanager
    async def lifespan(app):
        repo=initialize(settings)
        app.state.repo=repo;app.state.scorer=Scorer(settings.model);app.state.stream_slots=BoundedSemaphore(3);app.state.runs={};app.state.run_lock=Lock();app.state.cancelled=0;app.state.explain_slots=BoundedSemaphore(1);app.state.assistant_slots=BoundedSemaphore(2)
        yield
    app=FastAPI(title="FinGuard AI",version="0.4.0",description="Synthetic-only, evidence-driven fraud investigation agent. Local demo; no autonomous financial actions.",lifespan=lifespan,docs_url=None if security.public else "/docs",redoc_url=None if security.public else "/redoc",openapi_url=None if security.public else "/openapi.json")
    app.add_middleware(CORSMiddleware,allow_origins=["http://localhost:5173","http://127.0.0.1:5173"],allow_methods=["GET","POST"],allow_headers=["Content-Type"],allow_credentials=False)
    app.add_middleware(Safeguards,security=security)
    def repo():return app.state.repo
    def get_tx(txid):
        t=repo().transaction(txid)
        if not t:raise HTTPException(404,"Transaction not found")
        return t
    frontend=FilePath(__file__).resolve().parent.parent/"frontend"/"dist"

    def record(result):
        repo().save_investigation(result)
        logger.warning(json.dumps({"event":"investigation_saved","id":result["id"],"duration_ms":result["elapsed_ms"],"tools":len(result["trace"]),"failed_tools":len(result["failed_tools"]),"failed_attempts":sum(t["status"]=="failed" for t in result["trace"]),"recovery_attempts":result.get("recovery_attempts",0)}))
    @app.get("/api/v1/auth/session")
    def session(request:Request):
        return {"mode":settings.mode,"role":security.role(request),"synthetic_creation":not security.public,"demo_access":security.demo_access}
    @app.post("/api/v1/auth/login")
    def login(body:LoginRequest,response:Response):
        expected=settings.analyst_password if body.role=="analyst" else settings.viewer_password
        if security.public and not hmac.compare_digest(body.password.encode(),expected.encode()):raise HTTPException(401,"Invalid credentials")
        if security.public:response.set_cookie(COOKIE,security.token(body.role),httponly=True,secure=True,samesite="strict",max_age=28800)
        return {"mode":settings.mode,"role":body.role if security.public else "analyst","synthetic_creation":not security.public,"demo_access":security.demo_access}
    @app.post("/api/v1/auth/demo")
    def demo_login(response:Response):
        if not security.demo_access:raise HTTPException(403,"Guest access disabled")
        response.set_cookie(COOKIE,security.token("demo"),httponly=True,secure=True,samesite="strict",max_age=28800)
        return {"mode":settings.mode,"role":"demo","synthetic_creation":False,"demo_access":True}
    @app.post("/api/v1/auth/logout")
    def logout(response:Response):
        response.delete_cookie(COOKIE,secure=security.public,httponly=True,samesite="strict")
        return {"ok":True}
    @app.get("/api/v1/observability")
    def observability():
        rows=repo().all("SELECT result_json FROM investigations ORDER BY created_at DESC LIMIT 1000")
        results=[json.loads(r["result_json"]) for r in rows];n=len(results);tools=sum(len(r["trace"]) for r in results);failed=sum(sum(t["status"]=="failed" for t in r["trace"]) for r in results)
        with app.state.run_lock:active=len(app.state.runs);cancelled=app.state.cancelled
        return {"sample_size":n,"average_duration_ms":round(sum(r["elapsed_ms"] for r in results)/n,2) if n else 0,"tool_checks":tools,"tool_failures":failed,"tool_failure_rate":failed/tools if tools else 0,"active_streams":active,"cancelled_since_start":cancelled,"model":"ready","frontend":"ready" if (frontend/"index.html").is_file() else "missing","recovery_attempts":sum(r.get("recovery_attempts",0) for r in results)}
    @app.post("/api/v1/simulator/tick",status_code=201)
    def simulation(body:SimulatorRequest):
        if not app.state.stream_slots.acquire(blocking=False):raise HTTPException(429,"All investigation slots busy")
        try:
            pattern,tx=tick(repo(),body.pattern)
            result=investigate(repo(),app.state.scorer,tx,settings);record(result)
            return {"scenario":pattern,"transaction":tx,"investigation":result}
        finally:app.state.stream_slots.release()
    @app.get("/")
    def root():
        if (frontend/"index.html").is_file():return RedirectResponse("/app/")
        return {"name":"FinGuard AI","version":"0.4.0","docs":"/docs","demo_cases":"/api/v1/demo/cases","scope":"synthetic demo only"}
    @app.get("/api/v1/dashboard")
    def dashboard():return repo().dashboard()
    @app.api_route("/healthz",methods=["GET","HEAD"],include_in_schema=False)
    def readiness():
        repo().one("SELECT 1 AS ready")
        if not (frontend/"index.html").is_file():
            raise HTTPException(503,"Frontend unavailable")
        return {"status":"ok"}
    @app.get("/health")
    def health():
        repo().one("SELECT 1 AS ready")
        return {"status":"ok","database":"ready","model":"ready","frontend":"ready" if (frontend/"index.html").is_file() else "missing","planner":settings.planner}
    @app.get("/api/v1/meta")
    def meta():
        return {"dataset":"synthetic_demo","planner":settings.planner,"llm_configured":settings.planner=="llm" and bool(settings.llm_model),"assistant_llm_configured":settings.assistant_llm and bool(settings.llm_model),
                "accounts":repo().one("SELECT COUNT(*) AS count FROM accounts")["count"],
                "transactions":repo().one("SELECT COUNT(*) AS count FROM transactions")["count"],
                "investigations":repo().one("SELECT COUNT(*) AS count FROM investigations")["count"],
                "benchmark":app.state.scorer.metrics,"limitations":"Not real-world fraud performance; no enforcement."}
    @app.get("/api/v1/demo/cases")
    def cases():
        labels=["Routine transaction","Account takeover pattern","Shared recipient network","Transaction burst","Unusual but ambiguous"]
        return [{"title":name,"transaction":get_tx(txid)} for txid,name in zip(DEMO_IDS,labels)]
    @app.get("/api/v1/accounts")
    def accounts(limit:int=Query(30,ge=1,le=100),offset:int=Query(0,ge=0)):
        return repo().all("SELECT * FROM accounts ORDER BY id LIMIT ? OFFSET ?",(limit,offset))
    @app.get("/api/v1/transactions")
    def transactions(limit:int=Query(30,ge=1,le=100),offset:int=Query(0,ge=0),q:str=Query("",max_length=64)):
        return repo().list_transactions(limit,offset,q.strip())
    @app.get("/api/v1/transactions/{txid}")
    def transaction(txid:str=Path(pattern=IDENT)):return get_tx(txid)
    @app.post("/api/v1/transactions",status_code=201)
    def new_transaction(body:TransactionRequest):
        if not repo().account(body.account_id):raise HTTPException(404,"Synthetic account not found")
        t=body.model_dump()
        t["amount"]=round(t["amount"],2)
        if t["amount"]<=0:raise HTTPException(422,"Amount must be at least 0.01")
        # Single atomic serialized insertion; prevents time-order reversal from concurrent submissions.
        with repo().connect() as c:
            c.execute("BEGIN IMMEDIATE")
            latest=c.execute("SELECT MAX(timestamp) FROM transactions").fetchone()[0]
            t["timestamp"]=max(int(datetime.now(timezone.utc).timestamp()),(latest or 0)+1)
            t["id"]="USER-"+uuid4().hex[:24]
            c.execute("INSERT INTO transactions(id,account_id,recipient_id,timestamp,amount,city,device,channel) VALUES (:id,:account_id,:recipient_id,:timestamp,:amount,:city,:device,:channel)",t)
        return t
    @app.post("/api/v1/investigations",status_code=201)
    def new_investigation(body:InvestigationRequest):
        if not app.state.stream_slots.acquire(blocking=False):raise HTTPException(429,"All investigation slots busy")
        try:
            result=investigate(repo(),app.state.scorer,get_tx(body.transaction_id),settings);record(result);return result
        finally:app.state.stream_slots.release()
    @app.post("/api/v1/investigations/stream")
    def stream_investigation(body:InvestigationRequest):
        tx=get_tx(body.transaction_id)
        if not app.state.stream_slots.acquire(blocking=False):
            raise HTTPException(429,"All local investigation slots are busy; try again shortly")
        # A bounded tool budget provides an inherently bounded event count. No fake playback.
        queue=Queue();run_id=uuid4().hex;cancel=Event()
        with app.state.run_lock:app.state.runs[run_id]=cancel
        seq=0
        def emit(kind,data):
            nonlocal seq
            seq+=1
            queue.put({"type":kind,"sequence":seq,"time":utc_now(),"data":data})
        def run():
            try:
                emit("run_started",{"transaction_id":tx["id"],"planner":settings.planner,"run_id":run_id})
                result=investigate(repo(),app.state.scorer,tx,settings,event_sink=emit,cancel_event=cancel)
                with app.state.run_lock:
                    if cancel.is_set():raise CancelledInvestigation()
                    record(result);app.state.runs.pop(run_id,None)
                emit("run_finished",result)
            except CancelledInvestigation:
                with app.state.run_lock:app.state.cancelled+=1
                logger.warning(json.dumps({"event":"investigation_cancelled","run_id":run_id}))
                emit("run_cancelled",{"run_id":run_id})
            except Exception as exc:
                logger.error("Investigation stream failed: %s",type(exc).__name__)
                emit("run_error",{"message":"Investigation could not complete or be saved. Check local server logs."})
            finally:
                with app.state.run_lock:app.state.runs.pop(run_id,None)
                app.state.stream_slots.release()
                queue.put(None)
        try:
            Thread(target=run,daemon=True,name="finguard-investigation").start()
        except Exception:
            with app.state.run_lock:app.state.runs.pop(run_id,None)
            app.state.stream_slots.release()
            raise HTTPException(503,"Unable to start investigation")
        async def events():
            last=monotonic()
            try:
                while True:
                    try:event=await asyncio.to_thread(queue.get,True,.5)
                    except Empty:
                        if monotonic()-last>=10:
                            yield json.dumps({"type":"heartbeat","time":utc_now()})+"\n";last=monotonic()
                        continue
                    if event is None:break
                    yield json.dumps(event,allow_nan=False,separators=(",",":"))+"\n";last=monotonic()
            finally:
                with app.state.run_lock:
                    if run_id in app.state.runs:cancel.set()
        return StreamingResponse(events(),media_type="application/x-ndjson",
            headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})
    @app.post("/api/v1/investigations/runs/{run_id}/cancel")
    def cancel_run(run_id:str=Path(pattern=IDENT)):
        with app.state.run_lock:
            ev=app.state.runs.get(run_id)
            if ev is None:raise HTTPException(409,"Run already finished or unavailable")
            ev.set()
        return {"cancellation_requested":True}
    @app.get("/api/v1/notifications")
    def notifications(limit:int=Query(50,ge=1,le=100),unread_only:bool=False):
        return repo().notifications(limit,unread_only)
    @app.post("/api/v1/notifications/{nid}/read")
    def read_notification(nid:int=Path(ge=1)):
        if not repo().mark_notification(nid,utc_now()):raise HTTPException(404,"Notification not found")
        return {"ok":True}
    @app.post("/api/v1/assistant/query")
    def assistant(body:AssistantRequest):
        if any(not re.fullmatch(IDENT,i) for i in body.case_ids):raise HTTPException(422,"Invalid case ID")
        if not app.state.assistant_slots.acquire(blocking=False):raise HTTPException(429,"Assistant busy; retry shortly")
        try:return assistant_answer(repo(),settings,body.question,body.case_ids,body.account_id,body.use_llm)
        finally:app.state.assistant_slots.release()
    @app.get("/api/v1/investigations/{iid}/explanation")
    def explanation(iid:str=Path(pattern=IDENT)):
        result=repo().investigation(iid)
        if not result:raise HTTPException(404,"Investigation not found")
        screen=next((e["details"] for e in result["evidence"] if e["tool"]=="model_screen"),{})
        scorer=app.state.scorer
        if screen.get("model_version")!=scorer.metrics["model_version"] or not screen.get("observed_features"):
            raise HTTPException(409,"Compatible saved model evidence unavailable")
        if not app.state.explain_slots.acquire(blocking=False):raise HTTPException(429,"Explanation worker is busy")
        try:
            value=shap_explain(scorer,screen["observed_features"])
            if abs(value["prediction"]-screen["model_score"])>1e-6:raise HTTPException(409,"Stored prediction differs from current artifact")
            return value
        finally:app.state.explain_slots.release()
    @app.post("/api/v1/investigations/{iid}/feedback")
    def feedback(body:FeedbackRequest,iid:str=Path(pattern=IDENT)):
        if not repo().investigation(iid):raise HTTPException(404,"Investigation not found")
        if body.requested_tool and body.category!="needs_more_evidence":raise HTTPException(422,"Only evidence-gap feedback can request a check")
        if body.category=="needs_more_evidence" and not body.requested_tool:raise HTTPException(422,"Choose a requested evidence check")
        if not repo().save_feedback(iid,body.category,body.requested_tool,body.note,utc_now()):raise HTTPException(409,"Feedback already recorded for this case")
        return repo().investigation(iid)
    @app.get("/api/v1/investigations/{iid}/report.pdf")
    def pdf(iid:str=Path(pattern=IDENT)):
        result=repo().investigation(iid)
        if not result:raise HTTPException(404,"Investigation not found")
        return Response(report_pdf(result,get_tx(result["transaction_id"])),media_type="application/pdf",headers={"Content-Disposition":f'attachment; filename="{iid}.pdf"'})
    @app.get("/api/v1/investigations")
    def investigations(limit:int=Query(30,ge=1,le=100),offset:int=Query(0,ge=0)):
        return repo().list_investigations(limit,offset)
    @app.get("/api/v1/investigations/{iid}")
    def investigation(iid:str=Path(pattern=IDENT)):
        result=repo().investigation(iid)
        if not result:raise HTTPException(404,"Investigation not found")
        return result
    @app.post("/api/v1/investigations/{iid}/review")
    def review(body:ReviewRequest,iid:str=Path(pattern=IDENT)):
        if not repo().investigation(iid):raise HTTPException(404,"Investigation not found")
        if not repo().review(iid,body.status,body.note,utc_now()):
            raise HTTPException(409,"Investigation already reviewed")
        return repo().investigation(iid)
    if (frontend/"index.html").is_file():
        app.mount("/app",StaticFiles(directory=frontend,html=True),name="dashboard")
    return app

app=create_app()
