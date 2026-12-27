# FinGuard AI 4.0 — AI Agent Hackathon submission checklist

## Project
FinGuard AI: an evidence-driven autonomous fraud investigation agent for smaller financial institutions. It screens fictional transactions, chooses specialized tools, verifies the evidence, explains the result and prioritizes human review. A rule-based adaptive planner plus a trained model are used in the verified offline mode. The configurable external LLM interface is optional and not claimed as live-tested.

## Submission requirements
- Public GitHub source repository: https://github.com/unbeatablecharan18/FinGuard-AI
- Public deployment URL: https://finguard-ai-ducw.onrender.com/ (Render Free, live-tested). Choose **Try interactive demo · no login needed**.
- Demo video: [FinGuard-AI-4.0-Demo.mp4](../demo/FinGuard-AI-4.0-Demo.mp4), 2 minutes 58 seconds, 1920×1080, silent explanatory captions, genuine browser interactions using the 4.0 project. The final login form received a small usability polish after recording; the core functionality is unchanged.
- When GitHub hosts a demo file, use the public video file link if the organizer accepts an MP4 URL; otherwise upload the supplied MP4 to the organizer's supported video host and verify the link from a signed-out browser.
- The source, hosted app and video are ready for submission on Unstop. User supplied deadline: 27 December 2026, 8:00 PM IST (30 hours after 26 December at 2 PM).

## Suggested submission description
FinGuard AI investigates suspicious financial transactions using an autonomous, evidence-driven agent. It selects read-only tools based on observed risk, adapts to related human feedback, retries transient failures within a bounded budget, and verifies references before producing an explainable outcome and PDF report. Interactive relationship graphs, multi-hop network evidence, calibrated synthetic screening scores, exact finite-reference SHAP attributions, alerts, an evidence-grounded assistant and role-based review support an analyst workflow. The application uses synthetic transactions and does not freeze accounts, block payments or determine fraud; authorized human review remains essential.

## Login and reviewer access
Local startup uses loopback and requires no login. Public mode is protected with distinct analyst and viewer passwords, supplied through hosting environment variables, with Secure/HttpOnly session cookies, origin checks, request limits and restricted synthetic mutation. No account sign-up is needed for the hackathon. The free Render Blueprint enables a separate, passwordless guest session. Reviewers can choose **Try interactive demo · no login needed** and run the real agent, browse fictional evidence, generate reports and use the offline assistant. Only the analyst role may record review or feedback decisions. Never commit credentials or enter real customer data; hosted demo history is shared. Guest access can be disabled via environment configuration.

## Final checks before submitting
- Open public GitHub repository while signed out.
- Live HTTPS guest demo checked in a separate browser: guest login, autonomous investigation, evidence, SHAP, assistant, report download, logout and restricted review controls. Analyst/viewer restrictions were also tested on local protected HTTPS.
- Open/play the public video and confirm the three-minute maximum; the delivered video is 178 seconds.
- Verify that the README, dependencies and Windows startup instructions match the final repository.
- Do not describe local simulation, synthetic-only benchmark or optional LLM mock tests as production validation.
- If the free host goes to sleep, wake and verify it before a live demo.
