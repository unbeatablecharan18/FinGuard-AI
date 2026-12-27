"""Single-process Render entrypoint. Not for an internet-facing raw Uvicorn listener."""
import os
import shutil
from pathlib import Path
from .config import Settings
from .security import Security

SEED_FILES=("demo.sqlite3","model-v2.joblib","metrics.json","dataset.json")

def seed_if_empty(root:Path,seed:Path)->bool:
    root.mkdir(parents=True,exist_ok=True)
    # Never overwrite a deployment's persisted fictional history.
    if any((root/name).exists() for name in SEED_FILES):
        return False
    if not all((seed/name).is_file() for name in SEED_FILES):
        raise RuntimeError("The image seed is incomplete; rebuild Dockerfile.render")
    for name in SEED_FILES:
        tmp=root/(name+".seed-copy")
        shutil.copyfile(seed/name,tmp)
        os.replace(tmp,root/name)
    return True

def main():
    import uvicorn
    if os.getenv("RENDER")!="true":
        raise RuntimeError("Render entrypoint requires the platform's RENDER=true environment")
    settings=Settings.from_env()
    if settings.mode!="public":
        raise RuntimeError("Render deployment must use protected public mode")
    Security(settings)  # Validate required secrets/origin before binding any listener.
    seed_if_empty(settings.root,Path(os.environ.get("FINGUARD_SEED","/opt/finguard-seed")))
    # Render terminates TLS and routes inbound public traffic to the internal port.
    # This trust setting is only used by the Render-specific entrypoint, never local or Caddy.
    uvicorn.run("finguard.api:app",host="0.0.0.0",port=int(os.environ.get("PORT","10000")),
                workers=1,proxy_headers=True,forwarded_allow_ips="*")

if __name__=="__main__":main()
