"""Run all five showcase investigations with no web server or API key."""
import argparse
import json
from pathlib import Path
from .config import Settings
from .bootstrap import initialize
from .model import Scorer
from .agent import investigate
from .synthetic import DEMO_IDS

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--json",type=Path,help="Write complete evidence and trace JSON to this path")
    p.add_argument("--persist",action="store_true",help="Save the demonstration investigations in the local database")
    args=p.parse_args()
    settings=Settings.from_env()
    repo=initialize(settings);scorer=Scorer(settings.model)
    results=[]
    print("FinGuard AI | synthetic demonstration")
    for tid in DEMO_IDS:
        result=investigate(repo,scorer,repo.transaction(tid),settings)
        results.append(result)
        if args.persist:repo.save_investigation(result)
        print(f"{tid:24} {result['risk_level']:12} points={result['risk_points']:3} verified={result['verified']}")
        print("  -> "+" -> ".join(item["tool"] for item in result["trace"]))
    if args.json:
        args.json.parent.mkdir(parents=True,exist_ok=True)
        args.json.write_text(json.dumps(results,indent=2,allow_nan=False),encoding="utf-8")
    if any(x["status"]!="completed" for x in results):raise SystemExit(1)
if __name__=="__main__":main()
