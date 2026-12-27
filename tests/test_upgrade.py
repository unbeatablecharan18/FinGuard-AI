import asyncio,csv,json,tempfile,unittest,secrets
from pathlib import Path
from dataclasses import replace
from threading import Event
from unittest.mock import patch
import httpx
from finguard.bootstrap import initialize
from finguard.config import Settings
from finguard.model import Scorer
from finguard.api import create_app
from finguard.agent import investigate,CancelledInvestigation
from finguard.features import FEATURES,training_rows
from finguard.workers import WORKERS
from scripts.evaluate_external import evaluate

class UpgradeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.settings=Settings(Path(cls.tmp.name));cls.repo=initialize(cls.settings);cls.scorer=Scorer(cls.settings.model)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def call(self,fn,settings=None,base="http://test.local"):
        async def run():
            app=create_app(settings or self.settings)
            async with app.router.lifespan_context(app):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url=base) as client:
                    await fn(client,app)
        asyncio.run(run())
    def test_calibration_and_workload(self):
        m=self.scorer.metrics
        self.assertLessEqual(m["validation_alert_rate"],m["validation_alert_budget"])
        self.assertLess(m["brier_score"],m["raw_test_brier_score"])
        self.assertEqual(len(m["cv_folds"]),3)
        self.assertGreater(m["precision"],.60)
    def test_specialist_boundary(self):
        with self.assertRaises(PermissionError):WORKERS["model_screen"].execute("verify",{},None)
        result=investigate(self.repo,self.scorer,self.repo.transaction("DEMO-MULE-NETWORK"),self.settings)
        self.assertEqual(len(result["agent_roles"]),4)
    def test_simulator_pdf_observability(self):
        async def check(c,a):
            for pattern in ("routine","takeover","burst","shared","cycle"):
                res=await c.post("/api/v1/simulator/tick",json={"pattern":pattern});self.assertEqual(res.status_code,201,res.text)
                val=res.json();r=val["investigation"]
                self.assertEqual(val["scenario"],pattern);self.assertTrue(r["verified"]);self.assertIsNotNone(r["model_probability"])
                if pattern=="cycle":
                    self.assertIn("CIRCULAR_TRANSFER",{s["code"] for s in r["signals"]})
                    e=next(e for e in r["evidence"] if e["tool"]=="network_patterns")
                    self.assertEqual(e["details"]["cycle"][0],e["details"]["cycle"][-1])
            pdf=await c.get("/api/v1/investigations/"+r["id"]+"/report.pdf")
            self.assertEqual(pdf.status_code,200);self.assertTrue(pdf.content.startswith(b"%PDF"))
            ob=(await c.get("/api/v1/observability")).json()
            self.assertGreaterEqual(ob["sample_size"],5);self.assertGreater(ob["tool_checks"],0)
        self.call(check)
    def test_public_permissions_and_origin(self):
        settings=replace(self.settings,mode="public",public_origin="https://test.local",session_secret=secrets.token_urlsafe(32),analyst_password=secrets.token_urlsafe(24),viewer_password=secrets.token_urlsafe(24))
        async def check(c,a):
            path="/api/v1/investigations";payload={"transaction_id":"DEMO-ROUTINE"};origin={"Origin":"https://test.local"}
            self.assertEqual((await c.get("/api/v1/dashboard")).status_code,401)
            self.assertEqual((await c.post("/api/v1/auth/login",json={"role":"viewer","password":"wrong"},headers=origin)).status_code,401)
            login=await c.post("/api/v1/auth/login",json={"role":"viewer","password":settings.viewer_password},headers=origin)
            self.assertEqual(login.status_code,200);self.assertIn("HttpOnly",login.headers["set-cookie"]);self.assertIn("Secure",login.headers["set-cookie"])
            self.assertEqual((await c.get("/api/v1/dashboard")).status_code,200)
            self.assertEqual((await c.post(path,json=payload,headers=origin)).status_code,403)
            self.assertEqual((await c.post("/api/v1/auth/login",json={"role":"analyst","password":settings.analyst_password},headers=origin)).status_code,200)
            self.assertEqual((await c.post(path,json=payload)).status_code,403)
            self.assertEqual((await c.post(path,json=payload,headers=origin)).status_code,201)
            self.assertEqual((await c.post("/api/v1/simulator/tick",json={},headers=origin)).status_code,403)
            self.assertEqual((await c.post("/api/v1/transactions",json={},headers=origin)).status_code,403)
            self.assertEqual((await c.post(path,content=b"x"*17000,headers=origin)).status_code,413)
            self.assertEqual((await c.get("http://test.local/health")).status_code,403)
            self.assertEqual((await c.get("/docs")).status_code,404)
            self.assertEqual((await c.post("/api/v1/auth/logout",headers=origin)).status_code,200)
            self.assertEqual((await c.get("/api/v1/dashboard")).status_code,401)
            for _ in range(5):result=await c.post("/api/v1/auth/login",json={"role":"viewer","password":"wrong"},headers=origin)
            self.assertEqual((await c.post("/api/v1/auth/login",json={"role":"viewer","password":"wrong"},headers=origin)).status_code,429)
        self.call(check,settings,"https://test.local")
    def test_public_guest_opt_in_and_restricted_access(self):
        base=replace(self.settings,mode="public",public_origin="https://test.local",session_secret=secrets.token_urlsafe(32),analyst_password=secrets.token_urlsafe(24),viewer_password=secrets.token_urlsafe(24))
        async def disabled(c,a):
            self.assertFalse((await c.get("/api/v1/auth/session")).json()["demo_access"])
            self.assertEqual((await c.post("/api/v1/auth/demo",headers={"Origin":"https://test.local"})).status_code,403)
        self.call(disabled,base,"https://test.local")
        async def enabled(c,a):
            headers={"Origin":"https://test.local"}
            self.assertEqual((await c.get("/api/v1/dashboard")).status_code,401)
            self.assertEqual((await c.post("/api/v1/auth/demo")).status_code,403)
            login=await c.post("/api/v1/auth/demo",headers=headers)
            self.assertEqual(login.status_code,200)
            self.assertEqual(login.json()["role"],"demo")
            self.assertIn("HttpOnly",login.headers["set-cookie"])
            self.assertIn("Secure",login.headers["set-cookie"])
            self.assertEqual((await c.get("/api/v1/dashboard")).status_code,200)
            r=await c.post("/api/v1/investigations",json={"transaction_id":"DEMO-ROUTINE"},headers=headers)
            self.assertEqual(r.status_code,201,r.text)
            iid=r.json()["id"]
            self.assertTrue(r.json()["verified"])
            self.assertEqual((await c.post("/api/v1/assistant/query",json={"question":"Summarize this case","case_ids":[iid]},headers=headers)).status_code,200)
            for path in ("/api/v1/investigations/"+iid+"/review","/api/v1/investigations/"+iid+"/feedback","/api/v1/notifications/1/read","/api/v1/transactions","/api/v1/simulator/tick"):
                self.assertEqual((await c.post(path,json={},headers=headers)).status_code,403,path)
            self.assertEqual((await c.get("/api/v1/investigations/"+iid+"/report.pdf")).status_code,200)
            self.assertEqual((await c.post("/api/v1/auth/logout",headers=headers)).status_code,200)
            self.assertEqual((await c.get("/api/v1/dashboard")).status_code,401)
        self.call(enabled,replace(base,public_demo_access=True),"https://test.local")
        with self.assertRaises(ValueError):create_app(replace(base,public_demo_access=True,assistant_llm=True))
    def test_bad_public_config_fails_closed(self):
        with self.assertRaises(ValueError):create_app(replace(self.settings,mode="public"))
    def test_cooperative_cancel_no_result(self):
        cancel=Event()
        def event_sink(kind,data):
            if kind=="tool_finished":cancel.set()
        with self.assertRaises(CancelledInvestigation):
            investigate(self.repo,self.scorer,self.repo.transaction("DEMO-MULE-NETWORK"),self.settings,event_sink=event_sink,cancel_event=cancel)
    def test_stream_cancel_endpoint(self):
        entered=Event()
        def slow(repo,scorer,tx,settings,**kwargs):
            entered.set()
            if kwargs["cancel_event"].wait(3):raise CancelledInvestigation()
            raise AssertionError("Cancellation not received")
        async def check(c,a):
            before=(await c.get("/api/v1/dashboard")).json()["investigations"]
            with patch("finguard.api.investigate",slow):
                task=asyncio.create_task(c.post("/api/v1/investigations/stream",json={"transaction_id":"DEMO-ROUTINE"}))
                self.assertTrue(await asyncio.to_thread(entered.wait,2))
                with a.state.run_lock:rid=next(iter(a.state.runs))
                self.assertEqual((await c.post("/api/v1/investigations/runs/"+rid+"/cancel",json={})).status_code,200)
                response=await task
                self.assertEqual(json.loads(response.text.splitlines()[-1])["type"],"run_cancelled")
            self.assertEqual((await c.get("/api/v1/dashboard")).json()["investigations"],before)
        self.call(check)
    def test_external_evaluator_synthetic_fixture_only(self):
        X,y,_=training_rows(self.repo);p=Path(self.tmp.name)/"synthetic-fixture.csv"
        normal=next(i for i,v in enumerate(y) if v==0);positive=next(i for i,v in enumerate(y) if v==1)
        with p.open("w",newline="") as f:
            writer=csv.writer(f);writer.writerow([*FEATURES,"label"])
            for i in (normal,positive):writer.writerow([*X[i],y[i]])
        result=evaluate(p,self.settings.model,"SYNTHETIC TEST FIXTURE, NOT EXTERNAL VALIDATION")
        self.assertEqual(result["records"],2);self.assertEqual(result["metrics"]["confusion_matrix"][0][0]+result["metrics"]["confusion_matrix"][0][1],1)
