# FinGuard AI
### Evidence-driven autonomous fraud investigation for smaller financial institutions

**Phase 4 — final hackathon release (v0.4.0)** | Synthetic demo only

FinGuard AI screens fictional financial transactions, investigates suspicious patterns with a bounded adaptive agent, verifies the evidence trail and recommends human review. It does not freeze accounts, transfer money, determine criminal guilt or make financial decisions.

## Hackathon submission

- **Project:** evidence-driven autonomous fraud investigation (synthetic demonstration).
- **Demo video:** [FinGuard-AI-4.0-Demo.mp4](demo/FinGuard-AI-4.0-Demo.mp4) (2:58, full HD, silent captions and real browser interactions).
- **Free hosting:** the included Render Blueprint and dedicated Dockerfile prepare a protected free-tier demo, without paid infrastructure. **[Open the deployed FinGuard AI](https://finguard-ai-ducw.onrender.com/)** — Render Free. The guest button allows judges to run the autonomous agent on fictional data without credentials. See [deployment instructions](docs/deployment.md).
- **Submission checklist:** [project description, demo information, reviewer access and final checks](docs/submission.md).

## Why FinGuard?

Traditional risk scores can leave investigators with an unexplained alert. FinGuard connects the screening score to specific evidence: amount deviations, unfamiliar recipients, bursts of activity, device/city changes and shared recipient networks. The investigation plan changes with each case. An ordinary transaction finishes quickly; an anomaly triggers additional targeted tools before verification.

## Quick start (Windows)

1. Extract the ZIP into a regular folder (not a compressed-folder preview).
2. Double-click **START-WINDOWS.bat**. It creates an isolated Python environment and installs dependencies when needed. Python 3.12 is recommended; the script falls back to the installed Python 3.
3. Wait for the browser to open the dashboard automatically, or visit **http://127.0.0.1:8000/**. The production-built React frontend is included, so Node.js is not required to run the application.
4. Choose **Start investigation** and select the shared-recipient demo. Press **Run investigation** to observe real tool events, evidence, outcome and network graph. API documentation remains available at **http://127.0.0.1:8000/docs**.
5. Stop the server with Ctrl+C.

For a self-contained command-line demo, double-click **RUN-DEMO-WINDOWS.bat**. To run the automated tests, double-click **RUN-TESTS-WINDOWS.bat**. First setup needs package access to PyPI; after installation the default agent and dataset generation work offline with no credentials.

### Manual setup (PowerShell)
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m finguard
```

### Linux/macOS
```sh
sh scripts/start.sh
```

All scripts first generate fictional data and train the local model when needed. No pretrained weights, paid API keys or external financial data are required. Runtime artifacts, transactions and investigation reviews are stored in the local `runtime/` directory. Keep it if you want to preserve investigation history. Do not run reset unless you want to erase all local demo history.

## Phase 4 quick demo (recommended)

1. Run **Shared recipient network** or the **Account takeover** demo.
2. Click **Calculate SHAP explanation** to decompose the actual synthetic-calibrated probability into 12 positive/negative feature contributions.
3. In **Agent feedback**, select *Needs more evidence*, request a device/location check and record a fictional note. On another investigation of that transaction or a related earlier-reviewed account/recipient, memory can request the extra check. It does not copy past risk points.
4. Click **Ask assistant about this case**; choose a suggested question, compare two saved cases, or ask about related accounts, today's activity, or priority cases. Answers contain stored evidence links.
5. Open **Notifications** to inspect saved high-risk/inconclusive alerts and mark them read.
6. In **Live simulator**, create a cycle. Explore the circular relationship and multi-hop upstream paths. The PDF evidence report includes the added network, memory, recovery and feedback context when present.
7. Read the **Supervisor self-correction** section: the bounded agent retries transient tool failures and refreshes inconsistent evidence; a healthy execution shows zero retries. Fault-injection tests verify actual recovery; persistent evidence errors remain inconclusive.

See [Phase 4 implementation and limits](docs/phase4.md) for the design, optional live provider configuration and validation instructions.

## Five demonstration cases

| Transaction ID | Expected risk | Primary investigation |
|---|---|---|
| DEMO-ROUTINE | Low | Routine screening, profile, verification |
| DEMO-ACCOUNT-TAKEOVER | High | Amount, device/city and recipient |
| DEMO-MULE-NETWORK | High | Shared recipient relationship graph |
| DEMO-VELOCITY | High | Multiple transactions in a short window |
| DEMO-AMBIGUOUS | Medium | Large payment, human review |

These are fictional scenarios, deliberately held out from training and benchmark metrics. The output risk level is not ground truth or proof.

## Dashboard preview

![FinGuard AI overview with saved investigations](artifacts/screenshots/04-overview-with-results.png)

![Recipient relationship graph](artifacts/screenshots/03-relationship-graph.png)

The dashboard includes real SQLite summary counts, transaction chart, investigation risk distribution, searchable/paginated ledger, synthetic transaction creation, persisted history, adaptive investigation workspace, streamed tool activity, interactive network graph (pan, zoom, node selection and payment table), detailed evidence and human review. Responsive desktop and mobile layouts have been tested in Chromium.

## Architecture

```mermaid
flowchart TD
    U[React dashboard] --> A[FastAPI]
    R[Transaction or demo case] --> A
    A --> B[SQLite]
    A --> P[Bounded investigation planner]
    P --> M[Random forest screening]
    M --> P
    P --> T[Read-only evidence tools]
    T --> B
    T --> P
    P --> V[Reference & chronology verification]
    V --> S[Evidence-based triage]
    S --> B
    S --> H[Human review]
    A --> L[NDJSON event stream]
    L --> U
```

See [docs/architecture.md](docs/architecture.md) for decision logic and safeguards and [docs/model-card.md](docs/model-card.md) for evaluation and limitations.

### What makes the agent autonomous?

The goal is to investigate a transaction and return a traceable triage result. The planner observes the model score and behavioral features, determines applicable tools, acts, incorporates the returned evidence, then repeats until no checks remain. It chooses different tool paths for each case and can expand checks after a new signal (e.g., velocity -> recipient relationships). Tool calls are read-only, allowlisted, one execution per tool and bounded by a step budget. Evidence failures or budget exhaustion return `inconclusive`, not a fabricated answer.

The offline default uses an explicit deterministic policy planner **plus a trained ML model**, not a generative LLM. It is an adaptive decision/act agent, not a disguised chat interface.

### Optional LLM-assisted tool selection

If an OpenAI-compatible chat-completions server (e.g., an installed local Ollama server with a supported model) is available, the planner can choose the next tool from a server-enforced eligible-tool set. Only short synthetic observation summaries are sent. A malformed response, ineligible tool or timeout falls back to the policy planner. Core risk calculations and tool outputs are never delegated to the LLM.

PowerShell example (replace model name with one already installed locally):
```powershell
$env:FINGUARD_PLANNER = "llm"
$env:FINGUARD_LLM_URL = "http://127.0.0.1:11434/v1"
$env:FINGUARD_LLM_MODEL = "YOUR_INSTALLED_MODEL"
.\.venv\Scripts\python.exe -m finguard
```
Set `FINGUARD_LLM_KEY` only if your selected endpoint needs authentication. Never commit it. To return to offline mode, set `FINGUARD_PLANNER=policy`. The LLM protocol and error fallback are verified using HTTP mocks, not a live model endpoint in this checkpoint.

## API

| Method | Path | Description |
|---|---|---|
| GET | /health | Startup and model/frontend readiness |
| GET | /api/v1/observability | Duration, tool failures, active/cancelled streams |
| POST | /api/v1/simulator/tick | Generate and investigate one fictional scenario (local only) |
| GET | /api/v1/investigations/{iid}/report.pdf | Download saved evidence PDF |
| POST | /api/v1/investigations/runs/{run_id}/cancel | Request cooperative cancellation |
| GET/POST | /api/v1/auth/session, login, logout | Public-mode role session |
| GET | /api/v1/meta | Dataset counts, planner and synthetic benchmark |
| GET | /api/v1/dashboard | Real dashboard counts, risk distribution, activity and recent results |
| GET | /api/v1/demo/cases | Curated scenario list |
| GET | /api/v1/accounts | Paginated fictional accounts |
| GET | /api/v1/transactions | Paginated transactions with optional q search |
| GET | /api/v1/transactions/{txid} | Transaction (no generated training label) |
| POST | /api/v1/transactions | Add a validated synthetic transaction |
| POST | /api/v1/investigations | Execute adaptive investigation and save evidence |
| POST | /api/v1/investigations/stream | Real NDJSON tool events and saved final result |
| GET | /api/v1/investigations | Paginated investigation summaries |
| GET | /api/v1/investigations/{iid} | Full stored investigation and trace |
| POST | /api/v1/investigations/{iid}/review | Record a single human review decision |
| POST | /api/v1/investigations/{iid}/feedback | Record evidence quality and optional requested check |
| GET | /api/v1/investigations/{iid}/explanation | Exact reference-based Shapley feature attributions |
| POST | /api/v1/assistant/query | Grounded supported-intent investigation question |
| GET | /api/v1/notifications | Persisted alerts with unread count |
| POST | /api/v1/notifications/{id}/read | Acknowledge an alert |

Example from PowerShell with the server running:
```powershell
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/v1/investigations' -ContentType 'application/json' -Body '{"transaction_id":"DEMO-MULE-NETWORK"}' | ConvertTo-Json -Depth 15
```

The result includes synthetic-calibrated model probability, heuristic risk points, evidence IDs, references, graph edges, structured trace, verification status and review recommendation. Raw internal labels are hidden from the API. Refer to Swagger for request schemas and [docs/dashboard.md](docs/dashboard.md) for dashboard behavior and verification.

## Live event contract

The frontend sends a streaming POST for the selected transaction. The server emits ordered `run_started`, `tool_started`, `tool_finished`, and `run_finished` events. A `tool_finished` event carries the exact tool trace and observation; `run_finished` is sent only after the completed investigation has been saved. A failed run sends `run_error`; a cooperative cancellation sends `run_cancelled`. Heartbeats are sent only when waiting for an event. The UI does not animate a fabricated investigation replay. Saved investigations explicitly identify their historical trace.

The default offline agent can complete in under a second, so an individual live status may be brief. There are no artificial delays. Three local stream slots bound concurrent investigations; disconnects signal cancellation; an already committed result remains saved. On an interrupted stream, consult investigation history instead of assuming it failed.

## Frontend development

The source uses React, TypeScript, Vite, Lucide icons, React Flow, Recharts and custom responsive CSS. The built frontend under `frontend/dist` is served on the same origin by FastAPI.

```sh
cd frontend
npm ci
npm run build
# optional development server, while FastAPI is listening on port 8000
npm run dev
```

Node.js is only needed to change and rebuild frontend source. The packaged dashboard works with the Python startup scripts.

## Validation

```sh
python -m unittest discover -s tests -v
python -m finguard.demo --json artifacts/latest-demo.json
python scripts/smoke_http.py
```

The included artifacts contain the actual recorded benchmark, 57-test original passing log and 58-test guest-access update, real localhost HTTP smoke-test results, TypeScript/Vite build log, desktop and mobile browser test results, screenshots, environment versions and five demonstration results. Synthetic performance is not proof of generalization to real data. All labels and account IDs are generated.

## Preserved Phase 3 features

- Supervisor coordinates four specialist tool agents with disjoint capabilities: screening, behavior, network, verification. Default planning is deterministic; not four independent LLMs.
- Live simulator with five scenario patterns plus mixed mode, automatic investigation and persistent evidence. Circular transfers use bounded observed account links in time order, not fund tracing.
- PDF evidence reports, synthetic-calibrated model probability and separate weighted risk contributions.
- Three-fold temporal CV, calibrated test Brier score, workload-aware threshold and a frozen-model external CSV evaluation tool. External validation is still pending.
- Public demo authentication/role protection, TLS/proxy scaffolding, rate and body limits, synthetic mutation disabled publicly, environment secrets and application metrics.
- Browser cancellation request, keyboard graph entity selector, review confirmation, loading skeleton, lazy-loaded routes and explicit optional Playwright dependency.
- Local Windows setup detects the Python version (3.11–3.13 accepted, 3.12 recommended); run SETUP-BROWSER-TESTS-WINDOWS.bat for Chromium tests. Alternatively set CHROMIUM_PATH to an existing browser executable. Windows itself has not been retested here.

**Verification:** 57 automated tests, 22 desktop/mobile browser checks plus 7 local HTTPS browser checks, TypeScript/Vite production build, actual HTTP smoke tests. The sample PDF and screenshots are included. See artifacts/ for measured results.

**Remaining for submission:** enter the verified public repository, live deployment and 2:58 demo video links into Unstop. Public HTTPS deployment and guest workflow were verified (see [live verification](artifacts/live-deployment-verification.json)). The 2:58 demo video is complete. Real-world dataset evaluation remains future work, not a verified outcome. The optional live LLM connection requires your configured model. Protocol tests used a real localhost test server and mocked responses, not a live model. The default offline paths were verified. Version 5.0 was not started.

**Guest demo:** choose **Try interactive demo · no login needed** on the hosted sign-in page. Guests can investigate existing fictional transactions, explore results and ask the policy-only assistant. Review, feedback, notification acknowledgement and transaction creation remain restricted. All hosted history is shared fictional data; never submit private notes or real financial data. Guest access is disabled by default outside the Render Blueprint.

**Security scope:** local mode is loopback-only, unauthenticated; protected public demo is opt-in via environment configuration. See [deployment instructions](docs/deployment.md). Never use real customer records or untrusted model artifacts. Not production-ready for financial decisions.
