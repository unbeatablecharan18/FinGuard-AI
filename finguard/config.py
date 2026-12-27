from dataclasses import dataclass
from pathlib import Path
import os

@dataclass(frozen=True)
class Settings:
    root: Path
    planner: str = "policy"
    llm_url: str = "http://127.0.0.1:11434/v1"
    llm_model: str = ""
    llm_key: str = ""
    llm_timeout: float = 10.0
    assistant_llm: bool = False
    max_steps: int = 8
    mode: str = "local"
    public_origin: str = ""
    session_secret: str = ""
    analyst_password: str = ""
    viewer_password: str = ""
    public_demo_access: bool = False

    @property
    def db(self): return self.root / "demo.sqlite3"
    @property
    def model(self): return self.root / "model-v2.joblib"
    @classmethod
    def from_env(cls):
        # Render supplies its own canonical HTTPS URL. Never infer this from request headers.
        render=os.getenv("RENDER")=="true"
        return cls(
            mode=os.getenv("FINGUARD_MODE","public" if render else "local"),
            public_origin=os.getenv("FINGUARD_PUBLIC_ORIGIN") or (os.getenv("RENDER_EXTERNAL_URL","") if render else ""),
            session_secret=os.getenv("FINGUARD_SESSION_SECRET",""),
            analyst_password=os.getenv("FINGUARD_ANALYST_PASSWORD",""),
            viewer_password=os.getenv("FINGUARD_VIEWER_PASSWORD",""),
            public_demo_access=os.getenv("FINGUARD_PUBLIC_DEMO_ACCESS","0")=="1",
            root=Path(os.getenv("FINGUARD_DATA", "runtime")).resolve(),
            planner=os.getenv("FINGUARD_PLANNER", "policy"),
            llm_url=os.getenv("FINGUARD_LLM_URL", "http://127.0.0.1:11434/v1"),
            llm_model=os.getenv("FINGUARD_LLM_MODEL", ""),
            llm_key=os.getenv("FINGUARD_LLM_KEY", ""),
            assistant_llm=os.getenv("FINGUARD_ASSISTANT_LLM","0")=="1",
            llm_timeout=min(30.0, max(0.5,float(os.getenv("FINGUARD_LLM_TIMEOUT","10")))),
        )
