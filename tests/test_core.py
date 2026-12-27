import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
from collections import Counter
from math import isfinite
import numpy as np
import httpx

from finguard.config import Settings
from finguard.bootstrap import initialize
from finguard.model import Scorer
from finguard.features import training_rows,from_repo,vector
from finguard.synthetic import DEMO_IDS
from finguard.agent import investigate
from finguard.planner import LLMPlanner,PolicyPlanner
from finguard.tools import TOOLS

class CoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.settings=Settings(Path(cls.temp.name))
        cls.repo=initialize(cls.settings)
        cls.scorer=Scorer(cls.settings.model)
    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()
    def run_case(self,case,**kw):
        return investigate(self.repo,self.scorer,self.repo.transaction(case),kw.pop("settings",self.settings),**kw)
    def test_dataset_and_curated_cases(self):
        self.assertEqual(self.repo.one("SELECT COUNT(*) AS c FROM accounts")["c"],90)
        self.assertGreater(self.repo.one("SELECT COUNT(*) AS c FROM transactions")["c"],10000)
        for name in DEMO_IDS:self.assertIsNotNone(self.repo.transaction(name))
    def test_benchmark_holdout(self):
        m=self.scorer.metrics
        self.assertEqual(m["train_count"]+m["calibration_count"]+m["validation_count"]+m["test_count"],
                         self.repo.one("SELECT COUNT(*) AS c FROM transactions WHERE id LIKE 'T%'")["c"])
        self.assertEqual(sum(map(sum,m["confusion_matrix"])),m["test_count"])
        self.assertGreater(m["roc_auc"],.80)
        self.assertGreater(m["recall"],.70)
        self.assertTrue(0<m["threshold"]<1)
    def test_feature_training_inference_parity(self):
        X,_,_=training_rows(self.repo)
        rows=self.repo.all("SELECT id FROM transactions WHERE id LIKE 'T%' ORDER BY timestamp,id")
        for i in [0,1,200,1100,5000,len(rows)-1]:
            tx=self.repo.transaction(rows[i]["id"])
            features,*_=from_repo(self.repo,tx)
            np.testing.assert_allclose(vector(features),X[i],rtol=0,atol=1e-9)
    def test_history_is_point_in_time(self):
        tx=self.repo.transaction("DEMO-MULE-NETWORK")
        for row in self.repo.account_history(tx,30*86400)+self.repo.recipient_history(tx,86400):
            self.assertLess((row["timestamp"],row["id"]),(tx["timestamp"],tx["id"]))
            self.assertNotIn("synthetic_label",row)
    def test_public_data_hides_labels(self):
        for tx in self.repo.list_transactions(100,0):
            self.assertNotIn("synthetic_label",tx)
    def test_routine_case_with_short_plan(self):
        r=self.run_case("DEMO-ROUTINE")
        self.assertEqual(r["risk_level"],"low")
        self.assertEqual([s["tool"] for s in r["trace"]],["model_screen","behavior_profile","verify"])
        self.assertFalse(r["human_review_required"])
    def test_takeover_case(self):
        r=self.run_case("DEMO-ACCOUNT-TAKEOVER")
        self.assertEqual(r["risk_level"],"high")
        self.assertIn("device_geo",[s["tool"] for s in r["trace"]])
        self.assertIn("DEVICE_GEO_CHANGE",{s["code"] for s in r["signals"]})
        self.assertTrue(r["human_review_required"])
    def test_network_case(self):
        r=self.run_case("DEMO-MULE-NETWORK")
        self.assertEqual(r["risk_level"],"high")
        network=next(e for e in r["evidence"] if e["tool"]=="recipient_network")
        self.assertGreaterEqual(network["details"]["prior_distinct_other_accounts"],5)
        self.assertGreater(len(network["details"]["graph"]["edges"]),5)
        self.assertNotIn("device_geo",[s["tool"] for s in r["trace"]])
    def test_velocity_case(self):
        r=self.run_case("DEMO-VELOCITY")
        self.assertEqual(r["risk_level"],"high")
        self.assertIn("TRANSACTION_BURST",{s["code"] for s in r["signals"]})
        self.assertIn("velocity",[s["tool"] for s in r["trace"]])
    def test_ambiguous_case(self):
        r=self.run_case("DEMO-AMBIGUOUS")
        self.assertEqual(r["risk_level"],"medium")
        self.assertEqual(r["recommendation"],"human_review")
    def test_plan_bounded_and_no_duplicate_tools(self):
        for tid in DEMO_IDS:
            r=self.run_case(tid)
            self.assertEqual(r["status"],"completed")
            self.assertTrue(r["verified"])
            tools=[e["tool"] for e in r["trace"]]
            self.assertEqual(len(tools),len(set(tools)))
            self.assertLessEqual(len(tools),self.settings.max_steps)
            self.assertEqual(tools[-1],"verify")
            self.assertTrue(all(e["status"]=="completed" for e in r["trace"]))
            self.assertEqual(r["pending_tools"],[])
            self.assertTrue(isfinite(r["model_score"]))
            self.assertEqual({s["evidence_id"] for s in r["signals"]} - {e["id"] for e in r["evidence"]},set())
    def test_budget_exhaustion_is_inconclusive(self):
        r=self.run_case("DEMO-ACCOUNT-TAKEOVER",settings=replace(self.settings,max_steps=2))
        self.assertEqual(r["risk_level"],"inconclusive")
        self.assertEqual(r["status"],"incomplete")
        self.assertFalse(r["verified"])
        self.assertTrue(r["pending_tools"])
    def test_tool_failure_returns_inconclusive_and_adapts(self):
        def failed(_):raise RuntimeError("private details should not leak")
        r=self.run_case("DEMO-ACCOUNT-TAKEOVER",toolset={**TOOLS,"model_screen":failed})
        self.assertEqual(r["risk_level"],"inconclusive")
        self.assertIn("model_screen",r["failed_tools"])
        self.assertIn("device_geo",[x["tool"] for x in r["trace"]])
        self.assertNotIn("private details",str(r))
    def test_invalid_evidence_reference(self):
        def invalid(c):
            e=TOOLS["behavior_profile"](c)
            e["references"]=["INVALID-REFERENCE"]
            return e
        r=self.run_case("DEMO-ROUTINE",toolset={**TOOLS,"behavior_profile":invalid})
        self.assertFalse(r["verified"])
        self.assertEqual(r["status"],"incomplete")
    def test_llm_choice_is_validated(self):
        s=replace(self.settings,planner="llm",llm_model="test-model",llm_url="https://mock.invalid/v1")
        def mock(request):
            self.assertTrue(request.url.path.endswith("/chat/completions"))
            return httpx.Response(200,json={"choices":[{"message":{"content":'{"tool":"recipient_network"}'}}]})
        p=LLMPlanner(s,transport=httpx.MockTransport(mock))
        r=self.run_case("DEMO-ACCOUNT-TAKEOVER",settings=s,planner=p)
        self.assertEqual(r["trace"][2]["tool"],"recipient_network")
        self.assertEqual(r["trace"][2]["planner"],"llm")
        self.assertEqual(r["risk_level"],"high")
    def test_llm_rejects_ineligible_tool(self):
        s=replace(self.settings,planner="llm",llm_model="test-model",llm_url="https://mock.invalid/v1")
        p=LLMPlanner(s,transport=httpx.MockTransport(lambda _:httpx.Response(200,json={"choices":[{"message":{"content":'{"tool":"freeze_account"}'}}]})))
        r=self.run_case("DEMO-ACCOUNT-TAKEOVER",settings=s,planner=p)
        self.assertNotIn("freeze_account",[e["tool"] for e in r["trace"]])
        self.assertIn("policy_fallback_llm_error",r["planner_used"])
    def test_llm_timeout_fallback(self):
        s=replace(self.settings,planner="llm",llm_model="test",llm_url="https://mock.invalid/v1")
        def timeout(request):raise httpx.ReadTimeout("simulated",request=request)
        p=LLMPlanner(s,transport=httpx.MockTransport(timeout))
        r=self.run_case("DEMO-ACCOUNT-TAKEOVER",settings=s,planner=p)
        self.assertIn("policy_fallback_llm_error",r["planner_used"])
        self.assertEqual(r["status"],"completed")
    def test_agent_event_callback_records_actual_tools(self):
        events=[]
        r=self.run_case("DEMO-ACCOUNT-TAKEOVER",event_sink=lambda event,data:events.append((event,data)))
        self.assertEqual(len(events),2*len(r["trace"]))
        for i,t in enumerate(r["trace"]):
            self.assertEqual(events[2*i][0],"tool_started")
            self.assertEqual(events[2*i][1]["tool"],t["tool"])
            self.assertEqual(events[2*i+1][0],"tool_finished")
            self.assertEqual(events[2*i+1][1]["trace"],t)
    def test_investigation_has_no_financial_side_effect(self):
        before=self.repo.one("SELECT COUNT(*) AS c FROM transactions")["c"]
        r=self.run_case("DEMO-ACCOUNT-TAKEOVER")
        self.assertEqual(before,self.repo.one("SELECT COUNT(*) AS c FROM transactions")["c"])
        self.assertEqual(r["recommendation"],"prioritize_human_review")
    def test_persist_result_and_reviews(self):
        r=self.run_case("DEMO-ROUTINE")
        self.repo.save_investigation(r)
        self.assertEqual(self.repo.investigation(r["id"])["trace"],r["trace"])
        self.assertEqual(self.repo.review(r["id"],"reviewed_no_action","Reviewed synthetic case","now"),1)
        self.assertEqual(self.repo.review(r["id"],"escalated_for_manual_investigation","Overwrite","later"),0)
        self.assertEqual(self.repo.investigation(r["id"])["review"]["review_status"],"reviewed_no_action")

if __name__=="__main__":unittest.main()
