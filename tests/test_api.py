import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from datetime import datetime
import httpx
from finguard.config import Settings
from finguard.bootstrap import initialize
from finguard.api import create_app

class APITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.settings=Settings(Path(cls.temp.name))
        initialize(cls.settings)
    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()
    def calls(self,handler):
        async def scenario():
            app=create_app(self.settings)
            async with app.router.lifespan_context(app):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test.local") as client:
                    await handler(client)
        asyncio.run(scenario())
    def test_health_meta_docs(self):
        async def run(c):
            self.assertEqual((await c.get("/health")).json()["status"],"ok")
            m=(await c.get("/api/v1/meta")).json()
            self.assertEqual(m["dataset"],"synthetic_demo")
            self.assertEqual(m["accounts"],90)
            self.assertEqual((await c.get("/docs")).status_code,200)
            self.assertEqual((await c.get("/openapi.json")).status_code,200)
        self.calls(run)
    def test_demo_end_to_end(self):
        async def run(c):
            cases=(await c.get("/api/v1/demo/cases")).json()
            self.assertEqual(len(cases),5)
            for case in cases:
                r=await c.post("/api/v1/investigations",json={"transaction_id":case["transaction"]["id"]})
                self.assertEqual(r.status_code,201,r.text)
                self.assertTrue(r.json()["verified"])
                fetched=await c.get("/api/v1/investigations/"+r.json()["id"])
                self.assertEqual(fetched.json()["trace"],r.json()["trace"])
            self.assertGreaterEqual(len((await c.get("/api/v1/investigations?limit=20")).json()),5)
        self.calls(run)
    def test_new_transaction_and_investigation(self):
        async def run(c):
            account=(await c.get("/api/v1/accounts?limit=1")).json()[0]
            payload={"account_id":account["id"],"recipient_id":"MER-TEST","amount":1000,
                     "city":account["home_city"],"device":account["usual_device"]}
            a=await c.post("/api/v1/transactions",json=payload)
            b=await c.post("/api/v1/transactions",json=payload)
            self.assertEqual(a.status_code,201,a.text);self.assertEqual(b.status_code,201)
            self.assertLess(a.json()["timestamp"],b.json()["timestamp"])
            self.assertNotEqual(a.json()["id"],b.json()["id"])
            self.assertEqual((await c.post("/api/v1/investigations",json={"transaction_id":a.json()["id"]})).status_code,201)
        self.calls(run)
    def test_reject_invalid_input(self):
        async def run(c):
            base={"account_id":"AC001","recipient_id":"MER-X","amount":50,"city":"Hyderabad","device":"DEV-X"}
            for change in [{"amount":0},{"amount":-1},{"amount":.001},{"amount":1e11},{"city":"unknown"},
                           {"account_id":"AC001' OR 1=1"},{"recipient_id":"bad;delete"},{"device":"<script>"},
                           {"synthetic_label":1},{"timestamp":1}]:
                r=await c.post("/api/v1/transactions",json={**base,**change})
                self.assertEqual(r.status_code,422,r.text)
            self.assertEqual((await c.post("/api/v1/transactions",json={**base,"account_id":"AC999"})).status_code,404)
            self.assertEqual((await c.post("/api/v1/investigations",json={"transaction_id":"NONEXISTENT"})).status_code,404)
            self.assertEqual((await c.get("/api/v1/transactions?limit=101")).status_code,422)
            self.assertEqual((await c.get("/api/v1/transactions?offset=-1")).status_code,422)
        self.calls(run)
    def test_review_route(self):
        async def run(c):
            r=(await c.post("/api/v1/investigations",json={"transaction_id":"DEMO-ROUTINE"})).json()
            iid=r["id"]
            url="/api/v1/investigations/"+iid+"/review"
            self.assertEqual((await c.post(url,json={"status":"freeze_account","note":"Bad"})).status_code,422)
            payload={"status":"reviewed_no_action","note":"Demo review only"}
            reviewed=await c.post(url,json=payload)
            self.assertEqual(reviewed.status_code,200)
            self.assertEqual(reviewed.json()["review"]["review_status"],"reviewed_no_action")
            self.assertEqual((await c.post(url,json=payload)).status_code,409)
        self.calls(run)
    def test_transaction_pagination_and_redaction(self):
        async def run(c):
            a=(await c.get("/api/v1/transactions?limit=3")).json()
            b=(await c.get("/api/v1/transactions?limit=3&offset=3")).json()
            self.assertFalse({x["id"] for x in a}&{x["id"] for x in b})
            self.assertTrue(all("synthetic_label" not in x for x in a+b))
            self.assertEqual((await c.get("/api/v1/transactions/NOPE")).status_code,404)
        self.calls(run)
    def test_stream_events_persist_exact_result(self):
        async def run(c):
            body={"transaction_id":"DEMO-MULE-NETWORK"}
            before=(await c.get("/api/v1/dashboard")).json()
            r=await c.post("/api/v1/investigations/stream",json=body)
            self.assertEqual(r.status_code,200)
            self.assertIn("application/x-ndjson",r.headers["content-type"])
            events=[json.loads(line) for line in r.text.splitlines() if line]
            self.assertEqual([e["sequence"] for e in events],list(range(1,len(events)+1)))
            self.assertEqual(events[0]["type"],"run_started")
            self.assertEqual(events[-1]["type"],"run_finished")
            result=events[-1]["data"]
            self.assertEqual(result["risk_level"],"high")
            self.assertEqual(len(events),2+len(result["trace"])*2)
            for i,t in enumerate(result["trace"]):
                start,finish=events[1+i*2:3+i*2]
                self.assertEqual(start["type"],"tool_started")
                self.assertEqual(start["data"]["status"],"running")
                self.assertEqual(start["data"]["tool"],t["tool"])
                self.assertEqual(finish["type"],"tool_finished")
                self.assertEqual(finish["data"]["trace"],t)
            self.assertEqual((await c.get("/api/v1/investigations/"+result["id"])).json(),result)
            after=(await c.get("/api/v1/dashboard")).json()
            self.assertEqual(after["investigations"],before["investigations"]+1)
            self.assertEqual(after["risk_counts"]["high"],before["risk_counts"]["high"]+1)
            self.assertEqual(after["awaiting_review"],before["awaiting_review"]+1)
        self.calls(run)
    def test_stream_invalid_transaction(self):
        async def run(c):
            self.assertEqual((await c.post("/api/v1/investigations/stream",json={"transaction_id":"NOTFOUND"})).status_code,404)
            self.assertEqual((await c.post("/api/v1/investigations/stream",json={"transaction_id":"invalid,query"})).status_code,422)
        self.calls(run)
    def test_search_and_dashboard_aggregation(self):
        async def run(c):
            r=await c.get("/api/v1/transactions?q=DEMO-ROUTINE")
            self.assertEqual(len(r.json()),1)
            self.assertEqual(r.json()[0]["id"],"DEMO-ROUTINE")
            self.assertEqual((await c.get("/api/v1/transactions?q=NOTAREALTX")).json(),[])
            self.assertEqual((await c.get("/api/v1/transactions?q="+("x"*65))).status_code,422)
            d=(await c.get("/api/v1/dashboard")).json()
            self.assertEqual(d["investigations"],sum(d["risk_counts"].values()))
            self.assertLessEqual(len(d["trend"]),14)
            self.assertEqual([x["date"] for x in d["trend"]],sorted(x["date"] for x in d["trend"]))
            self.assertTrue(all(x["count"]>0 for x in d["trend"]))
        self.calls(run)
    def test_cors_restricts_untrusted_origin(self):
        async def run(c):
            bad=await c.options("/api/v1/investigations",headers={"Origin":"https://untrusted.invalid","Access-Control-Request-Method":"POST"})
            self.assertEqual(bad.status_code,400)
            good=await c.options("/api/v1/investigations",headers={"Origin":"http://localhost:5173","Access-Control-Request-Method":"POST"})
            self.assertEqual(good.status_code,200)
        self.calls(run)

if __name__=="__main__":unittest.main()
