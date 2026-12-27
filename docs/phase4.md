# FinGuard AI 4.0 — implemented scope

4.0 preserves the verified 3.0 project, its model version, synthetic benchmark, local startup, live event stream, safety restrictions, review workflow and public-mode protections. This checkpoint does not start version 5.0, retrain on human feedback, claim real fraud detection, publish GitHub or provision hosting.

## Seven upgrades

| Feature | Implementation |
|---|---|
| Grounded conversational assistant | Natural-language supported-intent parser; selected case context; compare, related account cases, priority queue view, daily IST activity, pattern education. Returns facts and actual case/transaction/evidence references. Conversation is client-side and bounded to 12 recent turns; no arbitrary SQL or autonomous financial action. |
| Optional LLM | OpenAI-compatible HTTP chat-completions endpoint; existing allowlisted planner plus new assistant intent classifier. Explicit opt-in; server validates intent against a fixed enum. Deterministic server-rendered answers prevent model-generated case facts. Timeout, invalid output, oversized response and missing configuration fall back offline. Tested with mocks and a real HTTP test stub; **not verified against an actual live LLM provider**. |
| Persistent memory and feedback | New SQLite feedback table stores one evidence-quality entry per investigation. Reviewed related cases and feedback available before a run, with no future transaction rows, are retrieved by account/recipient (up to 5 distinct transactions). Explicit evidence-gap feedback can request additional current read-only checks. Same-transaction prior investigations can be recalled on rerun. No fraud labels or model retraining from reviewer opinions. |
| Self-correction | Retry a transient timeout/connection/SQLite operational failure once per tool, and refresh selected invalid-reference or inconsistent-source observations once when budget permits. Replan and verify final evidence. Every attempt is traceable; recoveries consume the original eight-step budget. Persistent failure, insufficient budget or failed verification remains inconclusive. No invented evidence or independent LLM reasoning claims. |
| Notifications | New high-risk and inconclusive outcomes generate one durable alert each, in the same SQLite transaction as the saved case. Unread count, latest 50, polling every 10 seconds, acknowledge/read, case link. Earlier Phase 3 alerts are not backfilled. Shared role inbox, not per-user email or push. |
| Advanced network analysis | Observe prior 24-hour internal account transfers, bounded to latest 2,000 rows. Identify directed loops and up to six upstream sequences with up to two earlier transfers plus the current transfer; validate source links, amounts and chronology. Not a claim of tracing the same money or detecting a criminal ring. |
| SHAP-style exact explanation | Exact finite-reference interventional Shapley values (all 4,096 coalitions across 12 features), using the existing calibrated model scorer, deduplicating identical hybrid vectors. Signed percentage-point contributions sum to prediction minus reference probability to numerical tolerance. Fixed fictional reference vector is disclosed; not TreeSHAP or a representative population background. No additional package or external API required. |

## Demonstrate optional live model connection

The default **offline** assistant is working without model downloads or API credentials. To use a real model, first have a compatible local or hosted chat-completions server and know its model identifier. The application never starts or downloads a model automatically.

Example for a local compatible server from PowerShell, replacing the placeholder with an installed model:

```powershell
$env:FINGUARD_ASSISTANT_LLM = "1"
$env:FINGUARD_LLM_URL = "http://127.0.0.1:11434/v1"
$env:FINGUARD_LLM_MODEL = "YOUR_INSTALLED_MODEL"
.\.venv\Scripts\python.exe scripts\verify_llm.py
.\.venv\Scripts\python.exe -m finguard --open-browser
```

If your provider needs a key, set FINGUARD_LLM_KEY as a server-side environment secret; do not commit it. If you also want the existing investigation planner to use the model, set FINGUARD_PLANNER=llm. The assistant opt-in checkbox controls whether a question is sent; it can still be used in offline mode. Provider output is restricted to intent selection, and all displayed case facts are generated from actual saved data. The verification script must report provider_verified true for a configured model before claiming it works live. Provider cost, local model speed, JSON reliability and availability depend on the selected model. Use only fictional questions; never share customer data.

## Mathematical attribution

For feature set N, observed vector x, fixed reference r and actual calibrated model f, define v(S) = f(x on S, r elsewhere). For each feature i, compute the weighted sum over all S not containing i of (v(S union i)-v(S)), with weight 1/(n * choose(n-1, |S|)). Because every coalition is evaluated, the attributions sum to f(x)-f(r). This is exact for this defined reference game; it is not conditional SHAP using a representative background dataset, and hybrid values may be unrealistic. SHAP describes model behaviour, while the risk-point rules describe separately observed screening signals. It does not explain causality or establish fraud.

## Verification and remaining constraints

Run the included 57 backend tests, browser checks and HTTP smoke test. The tests include failure injection, contradiction repair, memory chronology, feedback and notification persistence, API permissions, SHAP additivity and dummy-reference property, grounded responses and provider fallback. See artifacts for actual results. Windows startup and public Docker/Caddy scaffolding were not executed on Windows or public infrastructure in this environment. The external model connection has not been tested with an actual model and real-world model validation remains pending. Model benchmark is unchanged (synthetic only).
