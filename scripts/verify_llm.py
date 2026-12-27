"""Opt-in readiness check against your configured actual OpenAI-compatible model.

Does not download a model, install a provider, or use any credentials from files.
Sends a short fictional question, not saved transaction data.
"""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from finguard.config import Settings
from finguard.assistant import choose_intent
def main():
    settings=Settings.from_env()
    intent,mode=choose_intent("Summarize today's investigations",[],None,settings,True)
    print(json.dumps({"mode":mode,"intent":intent,"provider_verified":mode=="llm_intent_grounded" and intent=="daily_summary"},indent=2))
    return 0 if mode=="llm_intent_grounded" and intent=="daily_summary" else 1
if __name__=="__main__":sys.exit(main())
