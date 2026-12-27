import json
import argparse
from pathlib import Path
from .config import Settings
from .db import Repository
from .synthetic import generate
from .model import train

def initialize(settings:Settings,reset=False):
    settings.root.mkdir(parents=True,exist_ok=True)
    repo=Repository(settings.db)
    if reset:
        for p in (settings.db,settings.model,settings.root/"metrics.json",settings.root/"dataset.json",
                  Path(str(settings.db)+"-wal"),Path(str(settings.db)+"-shm")):
            p.unlink(missing_ok=True)
    repo.init()
    if not repo.one("SELECT id FROM accounts LIMIT 1"):
        dataset=generate(repo)
        (settings.root/"dataset.json").write_text(json.dumps(dataset,indent=2))
    if not settings.model.exists():
        metrics=train(repo,settings.model)
        (settings.root/"metrics.json").write_text(json.dumps(metrics,indent=2))
    return repo

if __name__=="__main__":
    p=argparse.ArgumentParser(description="Build fictional data & train model offline")
    p.add_argument("--reset",action="store_true",help="Erase local demo database, training artifact and reviews")
    args=p.parse_args()
    settings=Settings.from_env()
    initialize(settings,args.reset)
    print("FinGuard runtime ready:",settings.root)
    print((settings.root/"metrics.json").read_text() if (settings.root/"metrics.json").exists() else "Existing model retained.")
