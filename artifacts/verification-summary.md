# Final release verification — FinGuard AI v0.4.0
- 57/57 backend tests passed (53 previous, 4 new final release tests), on Python 3.12.16 Linux.
- 22/22 desktop/mobile Chromium checks passed on the final build (no page/console errors or warnings); 7/7 protected local HTTPS checks also passed.
- TypeScript/Vite production build passed; existing non-blocking third-party bundler directive warning is recorded.
- Render-like local startup and managed-proxy-header integration checks passed: readiness, role enforcement, correct origin and host checks, protected API, real investigation, SHAP explanation and PDF delivery. 3.66 s local startup from synthetic image seed; measured 182 MiB process RSS after checks. Real Render/Docker image and free-instance behavior are not verified by this local test.
- Real localhost HTTP smoke tests and five case demonstrations verified in Phase 4. Sample PDF and screenshot evidence included.
- 178-second Full HD MP4 created from genuine browser interactions (with explicit isolated transient fault-injection test); all video frames decoded without errors. Final login role descriptions were polished after recording.
- Synthetic benchmark unchanged: precision 63.52%, recall 74.26%, ROC-AUC 97.39%, F1 68.47%, 6.81% test alert rate. External evaluator tested on a synthetic fixture only; no non-synthetic dataset was supplied.
- Exact interventional Shapley attributions use a fixed fictional reference, not causal evidence or population-average importance. Feedback guides investigation planning, not model retraining.
- Default offline planner verified; optional live external LLM not verified with an actual model or provider.
- Windows scripts provided; this final release was tested on Linux, not Windows.
- Hosting config is deployment-ready scaffolding, not a claim of live public hosting. No paid infrastructure is required by the included Render Blueprint.
- Phase 5 was not started.

## Judge-access deployment update
- 58/58 backend tests passed, including opt-in guest authorization, investigation, assistant, report download, logout and restricted mutations. Guest access is policy-only and disabled by default outside the Render Blueprint.
- 9/9 local protected HTTPS browser checks passed including passwordless guest investigation and assistant; no page errors. The earlier screenshots and video show the original 4.0 workflow; guest access is a deployment-only addition.

## Live deployment verification
- Render Free Docker deployment succeeded and /healthz returned 200. Public guest access, dashboard, completed four-tool investigation, evidence verification, SHAP, assistant, PDF download and logout verified through the actual HTTPS URL.
- See live-deployment-verification.json for observed results, including the separately rebuilt synthetic benchmark. Local model metrics differ because build dependencies differ; neither is a real-world performance claim.
