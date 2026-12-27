"""Fresh-runtime HTTP smoke test through real Uvicorn, not ASGI test transport."""
import httpx
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

def main():
    root=Path(__file__).resolve().parents[1]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    with tempfile.TemporaryDirectory() as temp:
        env={**os.environ,"FINGUARD_DATA":str(Path(temp)/"runtime"),"FINGUARD_PLANNER":"policy"}
        logpath=Path(temp)/"uvicorn.log"
        with logpath.open("w+") as log:
            process=subprocess.Popen([sys.executable,"-m","uvicorn","finguard.api:app","--host","127.0.0.1","--port",str(port)],cwd=root,env=env,stdout=log,stderr=log)
            try:
                with httpx.Client(base_url=f"http://127.0.0.1:{port}",timeout=10,trust_env=False) as client:
                    deadline=time.monotonic()+90
                    while True:
                        if process.poll() is not None:raise RuntimeError("Server exited during startup")
                        try:
                            health=client.get("/health")
                            if health.status_code==200:break
                        except httpx.HTTPError:pass
                        if time.monotonic()>deadline:raise RuntimeError("Server startup timeout")
                        time.sleep(.25)
                    result={"fresh_runtime":True,"transport":"real localhost HTTP / Uvicorn","health":health.json(),"cases":[]}
                    cases=client.get("/api/v1/demo/cases")
                    cases.raise_for_status()
                    assert len(cases.json())==5
                    for case in cases.json():
                        tid=case["transaction"]["id"]
                        response=client.post("/api/v1/investigations",json={"transaction_id":tid})
                        assert response.status_code==201,response.text
                        report=response.json()
                        assert report["verified"] and report["status"]=="completed"
                        saved=client.get("/api/v1/investigations/"+report["id"])
                        assert saved.json()["evidence"]==report["evidence"]
                        result["cases"].append({"id":tid,"risk":report["risk_level"],"tools":[x["tool"] for x in report["trace"]],"verified":True})
                        assert "synthetic_label" not in case["transaction"]
                    review=client.post("/api/v1/investigations/"+report["id"]+"/review",json={"status":"escalated_for_manual_investigation","note":"Synthetic smoke test"})
                    assert review.status_code==200,review.text
                    assert client.get("/api/v1/transactions/DOES-NOT-EXIST").status_code==404
                    assert client.post("/api/v1/investigations",json={"transaction_id":"bad;input"}).status_code==422
                    # Open the real NDJSON stream and verify tool start/finish events precede the saved result.
                    with client.stream("POST","/api/v1/investigations/stream",json={"transaction_id":"DEMO-MULE-NETWORK"}) as streamed:
                        assert streamed.status_code==200
                        assert "application/x-ndjson" in streamed.headers["content-type"]
                        events=[json.loads(line) for line in streamed.iter_lines() if line]
                    assert events[0]["type"]=="run_started" and events[-1]["type"]=="run_finished"
                    report=events[-1]["data"]
                    assert len(events)==2+2*len(report["trace"])
                    assert [e["sequence"] for e in events]==list(range(1,len(events)+1))
                    assert client.get("/api/v1/investigations/"+report["id"]).json()==report
                    result["streaming_endpoint"]={"events":len(events),"tools":len(report["trace"]),"result_persisted":True}
                    if (root/"frontend/dist/index.html").is_file():
                        ui=client.get("/app/")
                        assert ui.status_code==200 and "FinGuard AI" in ui.text
                        result["bundled_frontend"]="passed"
                    simulation=client.post("/api/v1/simulator/tick",json={"pattern":"cycle"})
                    assert simulation.status_code==201,simulation.text
                    sim=simulation.json()["investigation"]
                    assert "CIRCULAR_TRANSFER" in {s["code"] for s in sim["signals"]}
                    assert client.get("/api/v1/investigations/"+sim["id"]+"/report.pdf").content.startswith(b"%PDF")
                    ob=client.get("/api/v1/observability").json()
                    assert ob["tool_checks"]>0 and ob["sample_size"]>=7
                    result["simulator_pdf_observability"]="passed"
                    explanation=client.get("/api/v1/investigations/"+sim["id"]+"/explanation")
                    assert explanation.status_code==200,explanation.text
                    x=explanation.json();assert len(x["contributions"])==12 and abs(x["additivity_residual"])<1e-8
                    ans=client.post("/api/v1/assistant/query",json={"question":"Why was this case flagged?","case_ids":[sim["id"]]})
                    assert ans.status_code==200 and ans.json()["facts"] and ans.json()["mode"]=="offline_grounded"
                    notices=client.get("/api/v1/notifications").json()
                    assert notices["unread"]>0
                    n=notices["items"][0];assert client.post(f'/api/v1/notifications/{n["id"]}/read').status_code==200
                    feedback=client.post("/api/v1/investigations/"+sim["id"]+"/feedback",json={"category":"needs_more_evidence","requested_tool":"device_geo","note":"Corroborate the observed device."})
                    assert feedback.status_code==200,feedback.text
                    follow=client.post("/api/v1/investigations",json={"transaction_id":sim["transaction_id"]})
                    assert follow.status_code==201 and "device_geo" in follow.json()["memory"]["requested_tools"]
                    assert any(t["tool"]=="device_geo" for t in follow.json()["trace"])
                    result["phase4"]={"shap_additivity":True,"assistant_grounded":True,"notifications_and_feedback":True,"memory_followup":True}
                    result["review_endpoint"]="passed"
                    result["validation"]="passed"
                    result["status"]="passed"
                    print(json.dumps(result,indent=2))
            except Exception:
                log.flush()
                print(logpath.read_text(),file=sys.stderr)
                raise
            finally:
                process.terminate()
                try:process.wait(timeout=10)
                except subprocess.TimeoutExpired:process.kill();process.wait()
if __name__=="__main__":main()
