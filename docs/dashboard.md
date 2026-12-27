# Dashboard and live activity checkpoint

## Main routes

- Overview: real counts and summary charts from SQLite; fair comparison only of saved investigation outcomes. Zero investigations on a fresh install is intentional.
- Transactions: server-side search by transaction ID, account, recipient, city or channel; paginated results; a validated fictional transaction creation form.
- Investigations: stored result history, risk filter on the current page and persisted human review state.
- Agent workspace: case selection, genuine live tool-event timeline, explanations, weighted risk points, synthetic-calibrated probability, evidence verification, interactive recipient links and review controls.

## Interaction model

The workspace can run any existing synthetic transaction. Tool decisions and outputs come from the backend. An NDJSON HTTP stream reports the real execution, with sequence numbers and times. The frontend updates the running/completed status and actual duration. Results only appear after successful persistence; an interrupted stream requests cooperative cancellation, but a committed result may already exist; consult history. There is no fake progress or fabricated graph.

The recipient graph displays only the payment edges actually emitted by the recipient-network tool; a non-network case shows an explicit empty state. Repeated links from the same account are aggregated as one visual edge, with the underlying payments accessible in the payment table. Selecting a node filters the shown payment list and sums. Pan, zoom and fit controls work on desktop and mobile. The bounded graph can include up to 25 payment edges, while its evidence aggregate covers the full observed time window. Shared recipients are not proof of illicit activity.

## Local verification

- 53 Python unit/integration tests include stream ordering and persistence, exact results, invalid inputs, search, aggregation, and the existing model and agent safeguards.
- Real Uvicorn HTTP smoke test verifies stream data and bundled dashboard.
- TypeScript checking and Vite production build.
- Chromium browser script tests dashboard numbers, different investigation paths, streamed trace, graph node selection, evidence expansion, review, search, historical results, new transaction creation, and mobile navigation.
- Screenshots under `artifacts/screenshots/` are actual browser captures of synthetic cases. Mobile Chromium viewport tests are not physical device certification.

The bundled frontend requires no Node.js to run. Windows scripts are provided but were not executed on a Windows host in this checkpoint.

## Phase 3

Live simulator, circular-transfer analysis, PDF download, explicit cancellation, role-aware sign-in, review confirmation, keyboard graph entity selector, loading skeletons, lazy-loaded route chunks, and system observability. Simulator is not exposed in public mode.

## Phase 4 user experience

- Investigation assistant, suggested questions, two-case context selection, account lookup and source-linked answers.
- Model explainability card with signed percentage-point SHAP contributions, prediction, reference and exact additivity check.
- Agent memory and feedback, links to prior cases, bounded self-correction summary, and multi-hop internal-payment paths.
- Notification centre with unread counts, immediate refresh after local outcomes, 10-second polling and persisted acknowledgement.
- Analysts can post feedback, ask the assistant, and acknowledge alerts. Viewer role can read saved cases and alerts but cannot use these write/compute POST operations.
- Model probability and heuristic risk points remain separately labeled. No new benchmark or production fraud claim is made.

## Remaining next milestone

Public hosting and actual HTTPS verification, public GitHub repository, final demo video, competition submission. Live optional LLM integration remains unverified against an actual provider; offline adaptive agent is verified.
