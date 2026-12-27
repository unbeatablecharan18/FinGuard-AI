"""Bounded adaptive tool selection; an optional LLM can select only eligible tools."""
import json
import httpx

class PolicyPlanner:
    def eligible(self, observations, failed):
        used=set(observations)|set(failed)
        for mandatory in ("model_screen","behavior_profile"):
            if mandatory not in used:return [mandatory]
        screen=observations.get("model_screen",{}).get("details",{})
        f=screen.get("observed_features",{})
        profile=observations.get("behavior_profile",{}).get("details",{})
        flagged=screen.get("flagged",False)
        # If the screening service failed, collect corroborating data instead of guessing.
        uncertain="model_screen" in failed or "behavior_profile" in failed
        choices=[]
        if screen.get("recipient_is_account"):choices.append("network_patterns")
        if f.get("count_1h",0)>=2 or f.get("sum_ratio_1h",0)>=4 or f.get("count_24h",0)>=6 or uncertain:
            choices.append("velocity")
        if f.get("new_device",0) or f.get("city_mismatch",0) or uncertain:choices.append("device_geo")
        if f.get("new_recipient_30d",0) or f.get("unique_senders_24h",0)>=3 or uncertain:
            choices.append("recipient_network")
        if flagged and not choices:
            choices.extend(["velocity","recipient_network"])
        # An explanation from one tool may uncover further checks even if the model is quiet.
        if "velocity" in observations and observations["velocity"]["signals"]:
            choices.append("recipient_network")
        if "device_geo" in observations and observations["device_geo"]["signals"]:
            choices.append("recipient_network")
        if profile.get("amount_ratio",0)>=3 and not choices:
            choices.append("velocity")
        eligible=[x for x in dict.fromkeys(choices) if x not in used]
        if eligible:return eligible
        return ["verify"] if "verify" not in used else []
    def choose(self,options,observations):
        return options[0],"policy"
    @staticmethod
    def reason(tool,observations):
        return {
            "model_screen":"Obtain the model's point-in-time screening result.",
            "behavior_profile":"Compare amount and payee with the account's historical baseline.",
            "velocity":"Check for concentrated activity or corroborate an uncertain screening result.",
            "device_geo":"Compare observed device and city with account baseline.",
            "recipient_network":"Investigate recipient novelty, shared recipients or correlated activity.",
            "network_patterns":"Search for time-ordered circular transfers between synthetic accounts.",
            "verify":"Validate the evidence references and event chronology before reporting."
        }[tool]

class LLMPlanner(PolicyPlanner):
    def __init__(self,settings,transport=None):
        self.settings=settings; self.transport=transport
    def choose(self,options,observations):
        if len(options)==1:return options[0],"policy_required"
        if not self.settings.llm_model:return options[0],"policy_fallback_missing_model"
        # Only synthetic, minimal structured observation summaries; no raw free-text data or keys.
        summaries={k:{"signal_codes":[s["code"] for s in v["signals"]],
                      "summary":v["summary"]} for k,v in observations.items()}
        prompt={"eligible_tools":options,"observations":summaries,
                "instruction":"Choose one eligible tool to investigate the most relevant evidence next. Return JSON only: {\"tool\":\"eligible tool name\"}."}
        headers={"Authorization":f"Bearer {self.settings.llm_key}"} if self.settings.llm_key else {}
        try:
            with httpx.Client(timeout=self.settings.llm_timeout,transport=self.transport,follow_redirects=False,trust_env=False) as client:
                resp=client.post(self.settings.llm_url.rstrip("/")+"/chat/completions",headers=headers,
                    json={"model":self.settings.llm_model,"messages":[{"role":"system","content":"You are a bounded investigation planner. Only choose a supplied read-only tool. Never provide a fraud verdict or call arbitrary tools."},{"role":"user","content":json.dumps(prompt)}],"temperature":0})
                resp.raise_for_status()
                tool=json.loads(resp.json()["choices"][0]["message"]["content"])["tool"]
                if not isinstance(tool,str) or tool not in options:raise ValueError("invalid tool")
                return tool,"llm"
        except (httpx.HTTPError,KeyError,IndexError,TypeError,ValueError):
            return options[0],"policy_fallback_llm_error"
