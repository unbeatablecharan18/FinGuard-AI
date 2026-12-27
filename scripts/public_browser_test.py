"""Optional local HTTPS browser integration (requires openssl executable).
Uses throwaway self-signed TLS and credentials; not a public certificate verification.
"""
import json,os,socket,subprocess,sys,tempfile,time,secrets
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
def main():
    with socket.socket() as sock:sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    base=f"https://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp);cert=folder/"cert.pem";key=folder/"key.pem"
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-keyout",str(key),"-out",str(cert),"-days","1","-subj","/CN=localhost","-addext","subjectAltName=IP:127.0.0.1"],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        env={**os.environ,"FINGUARD_MODE":"public","FINGUARD_PUBLIC_ORIGIN":base,"FINGUARD_SESSION_SECRET":secrets.token_urlsafe(32),"FINGUARD_ANALYST_PASSWORD":secrets.token_urlsafe(24),"FINGUARD_VIEWER_PASSWORD":secrets.token_urlsafe(24),"FINGUARD_DATA":str(folder/"runtime"),"FINGUARD_PLANNER":"policy","FINGUARD_PUBLIC_DEMO_ACCESS":"1"}
        if os.getenv("FINGUARD_TEST_SEED"):
            from shutil import copytree
            copytree(os.environ["FINGUARD_TEST_SEED"],folder/"runtime")
        with (folder/"server.log").open("w+") as log:
            process=subprocess.Popen([sys.executable,"-m","uvicorn","finguard.api:app","--host","127.0.0.1","--port",str(port),"--ssl-keyfile",str(key),"--ssl-certfile",str(cert)],env=env,cwd=ROOT,stdout=log,stderr=log)
            try:
                deadline=time.monotonic()+90
                while time.monotonic()<deadline:
                    if process.poll() is not None:raise RuntimeError("Server failed")
                    try:
                        if httpx.get(base+"/health",verify=False,timeout=1,trust_env=False).status_code==200:break
                    except httpx.HTTPError:pass
                    time.sleep(.25)
                else:raise RuntimeError("Startup timeout")
                with sync_playwright() as p:
                    browser=p.chromium.launch(**({"executable_path":os.environ["CHROMIUM_PATH"]} if os.environ.get("CHROMIUM_PATH") else {}),headless=True)
                    ctx=browser.new_context(ignore_https_errors=True,viewport={"width":1440,"height":900})
                    page=ctx.new_page();errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
                    page.goto(base+"/")
                    expect(page.get_by_role("heading",name="FinGuard AI")).to_be_visible()
                    page.locator("#role").select_option("viewer");page.locator("#password").fill(env["FINGUARD_VIEWER_PASSWORD"]);page.get_by_role("button",name="Sign in").click()
                    expect(page.get_by_role("heading",name="Financial risk overview")).to_be_visible()
                    assert page.get_by_role("button",name="Live simulator").count()==0
                    assert page.get_by_role("button",name="Investigation assistant",exact=True).count()==0
                    page.get_by_role("button",name="Transactions",exact=True).click()
                    expect(page.get_by_role("heading",name="Transaction explorer")).to_be_visible()
                    assert page.get_by_role("button",name="Add synthetic transaction").count()==0
                    page.get_by_role("button",name="Agent workspace").click()
                    expect(page.get_by_role("button",name="Run investigation",exact=True)).to_be_disabled()
                    page.get_by_role("button",name="Sign out").click()
                    expect(page.get_by_role("button",name="Sign in")).to_be_visible()
                    page.locator("#role").select_option("analyst");page.locator("#password").fill(env["FINGUARD_ANALYST_PASSWORD"]);page.get_by_role("button",name="Sign in").click()
                    expect(page.get_by_role("heading",name="Financial risk overview")).to_be_visible()
                    page.get_by_role("button",name="Start investigation").click()
                    page.get_by_role("button",name="Run investigation",exact=True).click()
                    expect(page.get_by_role("heading",name="Investigation outcome")).to_be_visible(timeout=20000)
                    page.get_by_role("button",name="Ask assistant about this case").click()
                    expect(page.get_by_role("heading",name="Investigation assistant")).to_be_visible()
                    page.get_by_role("button",name="Why was this case flagged?").click()
                    expect(page.locator(".assistant-reply").first).to_contain_text("Explanation of the selected investigation")
                    page.get_by_role("button",name="Agent workspace",exact=True).click()
                    expect(page.get_by_role("heading",name="Investigation outcome")).to_be_visible()
                    assert any(c["name"]=="finguard_session" and c["secure"] and c["httpOnly"] for c in ctx.cookies())
                    page.screenshot(path=ROOT/"artifacts/screenshots/09-protected-analyst.png",full_page=True,animations="disabled")
                    page.get_by_role("button",name="Sign out").click()
                    page.get_by_role("button",name="Try interactive demo").click()
                    expect(page.get_by_role("heading",name="Financial risk overview")).to_be_visible()
                    page.get_by_role("button",name="Start investigation").click()
                    page.get_by_role("button",name="Run investigation",exact=True).click()
                    expect(page.get_by_role("heading",name="Investigation outcome")).to_be_visible(timeout=20000)
                    assert page.get_by_role("button",name="Mark reviewed").count()==0
                    assert page.get_by_role("button",name="Escalate for manual investigation").count()==0
                    page.get_by_role("button",name="Ask assistant about this case").click()
                    expect(page.get_by_role("heading",name="Investigation assistant")).to_be_visible()
                    page.get_by_role("button",name="Why was this case flagged?").click()
                    expect(page.locator(".assistant-reply").first).to_contain_text("Explanation of the selected investigation")
                    assert not errors,errors
                    browser.close()
                result={"status":"passed","transport":"local self-signed HTTPS (browser certificate trust bypass only for this test)","checks":["viewer sign-in","read-only viewer controls","public synthetic creation and simulator controls hidden","logout","analyst sign-in and investigation","secure HttpOnly cookie","analyst assistant query and viewer assistant restriction","passwordless guest investigation and restricted review","guest assistant query"],"page_errors":errors,"public_deployment_verified":False}
                (ROOT/"artifacts/public-browser-test-results.json").write_text(json.dumps(result,indent=2))
                print(json.dumps(result,indent=2))
            except Exception:
                log.flush();print((folder/"server.log").read_text(),file=sys.stderr);raise
            finally:
                process.terminate()
                try:process.wait(timeout=10)
                except subprocess.TimeoutExpired:process.kill();process.wait()
if __name__=="__main__":main()
