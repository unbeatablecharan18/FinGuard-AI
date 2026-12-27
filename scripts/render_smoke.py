"""Exercise the Render entrypoint locally with simulated managed-proxy headers.

This is not a live Render deployment or a real TLS handshake. Use a prebuilt
synthetic seed directory or run the bootstrap in a temporary folder first.
"""
import argparse,json,os,secrets,socket,subprocess,sys,tempfile,time
from pathlib import Path
import httpx
ROOT=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--seed",type=Path,required=True)
    args=p.parse_args();seed=args.seed.resolve()
    with tempfile.TemporaryDirectory() as tmp,socket.socket() as sock:
        sock.bind(("127.0.0.1",0));port=sock.getsockname()[1];sock.close()
        origin="https://demo.onrender.com";analyst=secrets.token_urlsafe(20);viewer=secrets.token_urlsafe(20)
        env={**os.environ,"RENDER":"true","RENDER_EXTERNAL_URL":origin,"FINGUARD_PUBLIC_ORIGIN":"",
          "FINGUARD_MODE":"public","FINGUARD_SESSION_SECRET":secrets.token_urlsafe(32),
          "FINGUARD_ANALYST_PASSWORD":analyst,"FINGUARD_VIEWER_PASSWORD":viewer,"FINGUARD_PLANNER":"policy",
          "FINGUARD_ASSISTANT_LLM":"0","FINGUARD_DATA":tmp+"/data","FINGUARD_SEED":str(seed),"PORT":str(port),
          "OMP_NUM_THREADS":"1","OPENBLAS_NUM_THREADS":"1","MKL_NUM_THREADS":"1","LOKY_MAX_CPU_COUNT":"1"}
        with open(tmp+"/server.log","w+") as log:
            t=time.monotonic()
            process=subprocess.Popen([sys.executable,"-m","finguard.render_start"],cwd=ROOT,env=env,stdout=log,stderr=log)
            base=f"http://127.0.0.1:{port}";checks=[]
            try:
                with httpx.Client(base_url=base,timeout=20,trust_env=False) as c:
                    while time.monotonic()-t<45:
                        if process.poll() is not None:raise RuntimeError("Startup failed")
                        try:
                            if c.get("/healthz").status_code==200:break
                        except httpx.HTTPError:pass
                        time.sleep(.2)
                    else:raise AssertionError("Readiness timeout")
                    startup=round(time.monotonic()-t,2)
                    assert c.get("/healthz").json()=={"status":"ok"}
                    assert c.get("/api/v1/dashboard").status_code==403
                    checks+=["internal readiness, external application requires HTTPS and exact host"]
                    proxy={"Host":"demo.onrender.com","X-Forwarded-Proto":"https","X-Forwarded-For":"203.0.113.10","Origin":origin}
                    assert c.get("/api/v1/dashboard",headers=proxy).status_code==401
                    assert c.get("/app/",headers=proxy).status_code==200
                    assert c.get("/api/v1/dashboard",headers={**proxy,"Host":"wrong.example"}).status_code==403
                    checks+=["frontend served, unauthorized protected API and wrong host rejected"]
                    def login(role,password):
                        res=c.post("/api/v1/auth/login",headers=proxy,json={"role":role,"password":password})
                        assert res.status_code==200,res.text
                        assert all(x in res.headers["set-cookie"] for x in ["HttpOnly","Secure","SameSite=strict"])
                        return {**proxy,"Cookie":"finguard_session="+res.cookies["finguard_session"]}
                    pv=login("viewer",viewer)
                    assert c.get("/api/v1/dashboard",headers=pv).status_code==200
                    assert c.post("/api/v1/investigations",headers=pv,json={"transaction_id":"DEMO-ROUTINE"}).status_code==403
                    checks+=["viewer session read-only"]
                    pa=login("analyst",analyst)
                    assert c.post("/api/v1/investigations",headers={**pa,"Origin":"https://wrong.example"},json={"transaction_id":"DEMO-ROUTINE"}).status_code==403
                    result=c.post("/api/v1/investigations",headers=pa,json={"transaction_id":"DEMO-ACCOUNT-TAKEOVER"})
                    assert result.status_code==201,result.text
                    assert result.json()["verified"] and result.json()["risk_level"]=="high"
                    assert c.post("/api/v1/simulator/tick",headers=pa,json={"pattern":"cycle"}).status_code==403
                    checks+=["analyst autonomous investigation, wrong origin and public synthetic mutation rejected"]
                    iid=result.json()["id"]
                    assert c.get("/api/v1/investigations/"+iid+"/report.pdf",headers=pa).content.startswith(b"%PDF")
                    assert c.get("/api/v1/investigations/"+iid+"/explanation",headers=pa).status_code==200
                    checks+=["real PDF export and SHAP endpoint"]
                    rss=None
                    status=Path(f"/proc/{process.pid}/status")
                    if status.exists():
                        rss=next((round(int(x.split()[1])/1024,1) for x in status.read_text().splitlines() if x.startswith("VmRSS:")),None)
                    print(json.dumps({"status":"passed","environment":"local Render-like proxy header simulation; no live host/container verified","startup_seconds":startup,"process_rss_mib_after_checks":rss,"checks":checks},indent=2))
            except Exception:
                log.flush();print(Path(tmp+"/server.log").read_text(),file=sys.stderr);raise
            finally:
                process.terminate()
                try:process.wait(timeout=10)
                except subprocess.TimeoutExpired:process.kill();process.wait()
if __name__=="__main__":main()
