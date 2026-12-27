import asyncio,json,math,tempfile,unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from dataclasses import replace
from threading import Event,Thread
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from unittest.mock import patch
import httpx
from finguard.config import Settings
from finguard.bootstrap import initialize
from finguard.model import Scorer
from finguard.agent import investigate,utc_now
from finguard.tools import TOOLS
from finguard.explain import explain,REFERENCE
from finguard.assistant import answer
from finguard.api import create_app
from finguard.simulator import tick

class Phase4Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.settings=Settings(Path(cls.tmp.name));cls.repo=initialize(cls.settings);cls.scorer=Scorer(cls.settings.model)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def run_case(self,tid="DEMO-ROUTINE",**kw):
        return investigate(self.repo,self.scorer,self.repo.transaction(tid),kw.pop("settings",self.settings),**kw)
    def call(self,fn,settings=None,base="http://test.local"):
        async def run():
            app=create_app(settings or self.settings)
            async with app.router.lifespan_context(app):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url=base) as c:await fn(c)
        asyncio.run(run())
    def test_bounded_transient_failure_recovers(self):
        calls=0
        def flaky(c):
            nonlocal calls
            calls+=1
            if calls==1:raise TimeoutError("private exception")
            return TOOLS["behavior_profile"](c)
        r=self.run_case(toolset={**TOOLS,"behavior_profile":flaky})
        self.assertEqual(r["status"],"completed");self.assertTrue(r["verified"]);self.assertEqual(r["recovery_attempts"],1)
        self.assertEqual(calls,2);self.assertNotIn("private exception",str(r))
        self.assertTrue(any(t["status"]=="failed" for t in r["trace"]))
        self.assertFalse(r["failed_tools"])
    def test_permanent_transient_failure_stays_inconclusive(self):
        def fail(c):raise TimeoutError()
        r=self.run_case(toolset={**TOOLS,"behavior_profile":fail})
        self.assertEqual(r["risk_level"],"inconclusive");self.assertEqual(r["recovery_attempts"],1)
        self.assertIn("behavior_profile",r["failed_tools"]);self.assertLessEqual(len(r["trace"]),self.settings.max_steps)
    def test_invalid_reference_refresh_and_reverify(self):
        calls=0
        def corrupt(c):
            nonlocal calls
            calls+=1
            result=TOOLS["behavior_profile"](c)
            if calls==1:result["references"]=["ABSENT"]
            return result
        r=self.run_case(toolset={**TOOLS,"behavior_profile":corrupt})
        self.assertTrue(r["verified"]);self.assertEqual(r["status"],"completed")
        self.assertEqual([t["tool"] for t in r["trace"]].count("verify"),2)
        self.assertEqual(r["recoveries"][0]["reason"],"invalid_evidence_references")
        self.assertEqual(r["trace"][-1]["tool"],"verify")
        self.assertNotIn("ABSENT",[ref for e in r["evidence"] for ref in e["references"]])
    def test_source_mismatch_recovers(self):
        calls=0
        def wrong_amount(c):
            nonlocal calls
            calls+=1
            result=TOOLS["behavior_profile"](c)
            if calls==1:result["details"]["amount"]+=100
            return result
        r=self.run_case(toolset={**TOOLS,"behavior_profile":wrong_amount})
        self.assertTrue(r["verified"]);self.assertEqual(r["status"],"completed")
        self.assertEqual(r["recoveries"][0]["reason"],"inconsistent_evidence")
        self.assertEqual(r["trace"][-1]["tool"],"verify")
    def test_recovery_respects_step_budget(self):
        def fail(c):raise TimeoutError()
        r=self.run_case(settings=replace(self.settings,max_steps=2),toolset={**TOOLS,"behavior_profile":fail})
        self.assertEqual(len(r["trace"]),2);self.assertEqual(r["risk_level"],"inconclusive")
    def test_feedback_memory_and_current_evidence(self):
        # Use a new transaction to avoid polluting baseline fixture cases.
        _,tx=tick(self.repo,"routine")
        first=self.run_case(tx["id"]);self.repo.save_investigation(first)
        self.assertEqual(self.repo.save_feedback(first["id"],"needs_more_evidence","device_geo","Check device baseline",utc_now()),1)
        self.assertEqual(self.repo.save_feedback(first["id"],"helpful",None,"duplicate",utc_now()),0)
        follow=self.run_case(tx["id"])
        self.assertTrue(any(c["case_id"]==first["id"] for c in follow["memory"]["cases"]))
        self.assertIn("device_geo",follow["memory"]["requested_tools"])
        self.assertIn("device_geo",[t["tool"] for t in follow["trace"]])
        self.assertFalse(any(s["code"].startswith("MEMORY") for s in follow["signals"]))
        self.assertTrue(follow["verified"])
    def test_future_transaction_and_future_feedback_excluded(self):
        _,future=tick(self.repo,"routine")
        r=self.run_case(future["id"]);self.repo.save_investigation(r)
        self.repo.save_feedback(r["id"],"needs_more_evidence","velocity","Synthetic test",utc_now())
        old=dict(future,timestamp=future["timestamp"]-1,id="TEMP")
        self.assertNotIn(r["id"],[m["case_id"] for m in self.repo.related_memory(old,utc_now())])
        r2=self.run_case(future["id"]);self.repo.save_investigation(r2)
        self.repo.save_feedback(r2["id"],"needs_more_evidence","velocity","Future test",(datetime.now(timezone.utc)+timedelta(days=1)).isoformat())
        self.assertNotIn(r2["id"],[m["case_id"] for m in self.repo.related_memory(future,utc_now())])
    def test_shap_additivity_and_unchanged_reference(self):
        r=self.run_case("DEMO-ACCOUNT-TAKEOVER");f=r["evidence"][0]["details"]["observed_features"];s=explain(self.scorer,f)
        self.assertEqual(s["coalitions"],4096);self.assertEqual(len(s["contributions"]),12)
        self.assertAlmostEqual(s["prediction"],r["model_probability"],places=7)
        self.assertAlmostEqual(s["base_probability"]+sum(c["contribution"] for c in s["contributions"]),s["prediction"],places=9)
        ref=explain(self.scorer,REFERENCE);self.assertTrue(all(abs(c["contribution"])<1e-12 for c in ref["contributions"]))
    def test_network_path_chronology_and_references(self):
        _,tx=tick(self.repo,"cycle");r=self.run_case(tx["id"])
        ev=next(e for e in r["evidence"] if e["tool"]=="network_patterns")
        paths=ev["details"]["upstream_paths"]
        self.assertTrue(paths);self.assertTrue(r["verified"])
        for path in paths:
            self.assertEqual(path[-1]["transaction_id"],tx["id"])
            for a,b in zip(path,path[1:]):
                self.assertEqual(a["target"],b["source"])
                self.assertLess((a["timestamp"],a["transaction_id"]),(b["timestamp"],b["transaction_id"]))
            for e in path:self.assertIn(e["transaction_id"],ev["references"])
    def test_assistant_offline_grounding_all_intents(self):
        a=self.run_case("DEMO-MULE-NETWORK");self.repo.save_investigation(a)
        b=self.run_case("DEMO-ACCOUNT-TAKEOVER");self.repo.save_investigation(b)
        for q,ids,intent in [
            ("Why was this case flagged?",[a["id"]],"explain_case"),
            ("Compare these two cases",[a["id"],b["id"]],"compare_cases"),
            ("Show related account investigations",[a["id"]],"related_cases"),
            ("Which cases need immediate attention?",[],"priority_cases"),
            ("Summarize today's investigations",[],"daily_summary"),
            ("Explain common fraud patterns",[],"explain_patterns")]:
            reply=answer(self.repo,self.settings,q,ids)
            self.assertEqual(reply["intent"],intent);self.assertEqual(reply["mode"],"offline_grounded")
            self.assertTrue(reply["answer"]);self.assertTrue(reply["facts"])
            for f in reply["facts"]:
                if f["case_id"]:
                    saved=self.repo.investigation(f["case_id"]);self.assertEqual(saved["transaction_id"],f["transaction_id"])
                    if f["evidence_id"]:self.assertIn(f["evidence_id"],[e["id"] for e in saved["evidence"]])
    def test_llm_intent_integration_and_invalid_fallback(self):
        settings=replace(self.settings,assistant_llm=True,llm_model="mock",llm_url="https://mock.invalid/v1")
        def mock(req):
            self.assertTrue(req.url.path.endswith("/chat/completions"))
            self.assertNotIn("review_note",req.content.decode())
            return httpx.Response(200,json={"choices":[{"message":{"content":'{"intent":"daily_summary"}'}}]})
        result=answer(self.repo,settings,"Report the current activity",use_llm=True,transport=httpx.MockTransport(mock))
        self.assertEqual(result["mode"],"llm_intent_grounded");self.assertEqual(result["intent"],"daily_summary")
        bad=httpx.MockTransport(lambda r:httpx.Response(200,json={"choices":[{"message":{"content":'{"intent":"freeze_account"}'}}]}))
        result=answer(self.repo,settings,"Explain common fraud patterns",use_llm=True,transport=bad)
        self.assertEqual(result["mode"],"offline_fallback_provider_error");self.assertEqual(result["intent"],"explain_patterns")
        self.assertEqual(answer(self.repo,self.settings,"Explain fraud patterns",use_llm=True)["mode"],"offline_fallback_not_configured")
    def test_llm_real_http_protocol_with_test_server(self):
        requests=[]
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                data=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append((self.path,data))
                value=json.dumps({"choices":[{"message":{"content":'{"intent":"daily_summary"}'}}]}).encode()
                self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(value)));self.end_headers();self.wfile.write(value)
            def log_message(self,*args):pass
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler);thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            settings=replace(self.settings,assistant_llm=True,llm_model="http-protocol-test-stub",llm_url=f"http://127.0.0.1:{server.server_port}/v1")
            response=answer(self.repo,settings,"Summarize today's investigations",use_llm=True)
            self.assertEqual(response["mode"],"llm_intent_grounded");self.assertEqual(requests[0][0],"/v1/chat/completions")
            self.assertEqual(requests[0][1]["model"],"http-protocol-test-stub")
        finally:server.shutdown();server.server_close();thread.join()
    def test_llm_transport_timeout_and_oversize(self):
        s=replace(self.settings,assistant_llm=True,llm_model="mock",llm_url="https://mock.invalid/v1")
        def timeout(req):raise httpx.ReadTimeout("test",request=req)
        for transport in (httpx.MockTransport(timeout),httpx.MockTransport(lambda _:httpx.Response(200,content=b"x"*33000))):
            self.assertEqual(answer(self.repo,s,"Explain fraud patterns",use_llm=True,transport=transport)["mode"],"offline_fallback_provider_error")
    def test_notifications_feedback_and_explanation_routes(self):
        async def check(c):
            initial=(await c.get("/api/v1/notifications")).json()["unread"]
            res=await c.post("/api/v1/investigations",json={"transaction_id":"DEMO-MULE-NETWORK"});self.assertEqual(res.status_code,201)
            r=res.json();iid=r["id"];path="/api/v1/investigations/"+iid
            notice=(await c.get("/api/v1/notifications")).json()
            self.assertEqual(notice["unread"],initial+1);n=next(x for x in notice["items"] if x["investigation_id"]==iid)
            self.assertEqual((await c.post(f'/api/v1/notifications/{n["id"]}/read')).status_code,200)
            self.assertEqual((await c.get("/api/v1/notifications")).json()["unread"],initial)
            self.assertEqual((await c.post(path+"/feedback",json={"category":"helpful","note":"Valid evidence","requested_tool":"velocity"})).status_code,422)
            data={"category":"needs_more_evidence","note":"Check again","requested_tool":"device_geo"}
            self.assertEqual((await c.post(path+"/feedback",json=data)).json()["feedback"]["requested_tool"],"device_geo")
            self.assertEqual((await c.post(path+"/feedback",json=data)).status_code,409)
            ex=await c.get(path+"/explanation");self.assertEqual(ex.status_code,200,ex.text)
            self.assertAlmostEqual(ex.json()["prediction"],r["model_probability"],places=7)
            response=await c.post("/api/v1/assistant/query",json={"question":"Why flagged?","case_ids":[iid]})
            self.assertEqual(response.status_code,200);self.assertEqual(response.json()["intent"],"explain_case")
            self.assertEqual((await c.post("/api/v1/assistant/query",json={"question":"test","case_ids":["bad;input"]})).status_code,422)
        self.call(check)
    def test_public_viewer_cannot_mutate(self):
        settings=replace(self.settings,mode="public",public_origin="https://test.local",session_secret="s"*40,analyst_password="analyst-123456",viewer_password="viewer-123456")
        async def check(c):
            headers={"Origin":"https://test.local"}
            self.assertEqual((await c.get("/api/v1/notifications")).status_code,401)
            await c.post("/api/v1/auth/login",json={"role":"viewer","password":settings.viewer_password},headers=headers)
            self.assertEqual((await c.get("/api/v1/notifications")).status_code,200)
            for path in ["/api/v1/notifications/1/read","/api/v1/investigations/INV-1/feedback","/api/v1/assistant/query"]:
                self.assertEqual((await c.post(path,json={},headers=headers)).status_code,403)
        self.call(check,settings,"https://test.local")
