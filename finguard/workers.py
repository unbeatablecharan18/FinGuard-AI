"""Specialist agents have disjoint tool capabilities and share supervisor evidence.
The supervisor controls ordering; each role enforces its own allowlist.
"""
from dataclasses import dataclass
@dataclass(frozen=True)
class Specialist:
    name:str
    capabilities:frozenset[str]
    def execute(self,tool,tools,context):
        if tool not in self.capabilities:raise PermissionError("Tool not authorized for specialist")
        result=tools[tool](context)
        if result["tool"]!=tool or not isinstance(result.get("signals"),list) or not isinstance(result.get("references"),list):
            raise ValueError("Invalid tool observation")
        return result
SPECIALISTS=(
    Specialist("Screening agent",frozenset({"model_screen"})),
    Specialist("Behavior agent",frozenset({"behavior_profile","velocity","device_geo"})),
    Specialist("Network agent",frozenset({"recipient_network","network_patterns"})),
    Specialist("Verification agent",frozenset({"verify"})),
)
WORKERS={tool:worker for worker in SPECIALISTS for tool in worker.capabilities}
