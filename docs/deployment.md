# Protected public hackathon demo (not a production fraud service)

## Local use
Run START-WINDOWS.bat. The default local mode binds to loopback and does not ask for credentials. Synthetic mutation and live simulation are available only in local mode. Never expose this listener directly to the internet with local mode.

## Public mode
A hosted demonstration can use the included Dockerfile, compose.yaml and Caddyfile. These are deployment scaffolding, not a provisioned service. The compose configuration assumes a Docker host with public network access, a domain whose DNS points at that host, and ports 80 and 443 available. Caddy terminates TLS and obtains a certificate; only the proxy is exposed. The application trusts forwarded scheme from the explicitly assigned proxy address only. If that subnet overlaps a host network, adjust the subnet, addresses and Uvicorn trusted IP together. An actual deployment and live HTTPS handshake must be verified before submission.

1. Copy .env.example to .env. Set FINGUARD_DOMAIN to your actual domain (no scheme). Generate independent random secrets/passwords locally, for example with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Set the session secret (at least 32 characters) and distinct analyst/viewer passwords (at least 12 characters).
2. Run `docker compose up --build -d`. The first boot trains the fictional model and may take a minute. Check container logs and visit the configured HTTPS address.
3. Verify HTTPS, login, analyst investigation/review, viewer read-only, synthetic creation blocked, logout, and downloadable PDF. Provide authorized judges with analyst credentials separately via the submission channel if they need to run an investigation. Do not commit or publish secrets.
4. Stop with `docker compose down`; data persists in the named volume. Use volume removal only if you explicitly want to erase fictional data.

## Safeguards
- Environment-configured public mode fails closed when required settings are absent. HTTPS and exact host are enforced by the app; mutating requests must come from the configured origin.
- Signed eight-hour HttpOnly, Secure, SameSite=Strict role cookies. Analyst can investigate/review; viewer can read evidence and download reports. Shared demonstration roles are not individual enterprise identity.
- 16 KiB incoming JSON request cap (including chunked requests), per-IP limit 180 requests/minute and 8 login attempts/minute, at most three simultaneous investigations in one process.
- Synthetic transaction creation and live simulator disabled for both public roles. Public API docs disabled. No real transactions, no enforcement capability.
- Structured investigation-completion/cancellation logs; average duration, failure count/rate and readiness indicators. Statistics use latest 1,000 saved outcomes; active/cancelled stream counters and rate limits are process-local.
- Secrets must stay server-side. Rotate the signing secret to invalidate all existing tokens. Logout removes that browser cookie; individual token revocation is not implemented.

## Phase 4 protections

The notification list and saved-case explanation are authenticated GET operations. Feedback, assistant requests and notification acknowledgement require analyst authorization and exact public origin for POST. The assistant has two concurrent worker slots, explanations have one. New alerts persist atomically with saved high-risk/inconclusive cases. They are shared within the demo roles, not personal inboxes. Optional external LLM interpretation defaults off; configure only a trusted provider and disclose it to demo users. It sends a deliberately bounded question for intent classification, never database rows or reviewer notes. The public Docker configuration continues using the offline agent by default.

## Boundaries
ASGI integration tests verified HTTPS scheme/host policy, cookie flags, authentication, role enforcement, origin validation, logout, request cap and rate limit. The protected UI also passed a real local HTTPS Chromium test with a throwaway self-signed certificate (the test browser bypasses trust checking for that certificate only). See artifacts/public-browser-test-results.json. Docker/Caddy configuration has not been deployed or tested against a publicly reachable host in this environment. A real service would require identity federation, per-user audit history, revocation, durable/distributed rate limits, secure secret store, monitoring and incident response, data isolation, retention policy, abuse/load/security testing and a professionally validated model. Do not expose real financial data.

## Render Free web service (live release)

**Verified public URL:** [https://finguard-ai-ducw.onrender.com/](https://finguard-ai-ducw.onrender.com/). The running service is Docker-based and on Render Free. Guest investigations, evidence, SHAP, assistant and PDF downloads were verified through the public URL.

The final release adds `render.yaml` and a separate `Dockerfile.render` for a single free web service. No paid database, disk, external model or additional service is required. Render documents its Free plan as $0/month, 512 MB RAM, subject to included usage and idle spin-down. Its ephemeral filesystem can be reset on restart or redeployment. Use only fictional data; this is not a production financial system.

1. Publish this repository, including the compiled `frontend/dist/` folder, to GitHub. Create a Render Blueprint from that repository, or create a Docker web service using `Dockerfile.render` with plan **Free** and health check path `/healthz`. Do not select a paid plan, additional service or persistent disk.
2. Provide distinct temporary analyst/viewer demo passwords (at least 12 characters) in the Render secret environment settings. The Blueprint generates the signing secret; for manual deployment, generate a random signing secret (at least 32 characters). Never add these values to the repo.
3. Keep `FINGUARD_MODE=public`, `FINGUARD_PLANNER=policy`, `FINGUARD_ASSISTANT_LLM=0`. Render supplies `RENDER_EXTERNAL_URL` and `PORT`; the Render-specific entrypoint uses that canonical HTTPS origin and configures the platform proxy trust boundary. Do not use this entrypoint on a directly exposed raw server.
4. The separate Docker image generates the synthetic dataset and trained model during its build, then seeds an empty runtime on start. It never replaces an existing runtime. The minimal unauthenticated readiness endpoint returns only a status and does not expose any app data.
5. The Render Blueprint explicitly enables `FINGUARD_PUBLIC_DEMO_ACCESS=1`. Judges can enter using **Try interactive demo · no login needed**, without private credentials. Guest sessions may read fictional evidence, run investigations, cancel their stream using its unguessable run ID, and use the local policy-only assistant; reviews, feedback, acknowledgements and synthetic transaction creation remain restricted. Guest investigation and assistant POSTs have a separate 12/minute per-IP limit; the normal login, general request and concurrency limits still apply. All demo history is shared synthetic data; do not enter private notes or real financial data. Disable guest access to close this public entry route. Verify the actual HTTPS URL, guest agent operation, report and the analyst/viewer restrictions. Keep analyst and viewer secrets private.
6. The Free service can sleep when idle; wake it and verify the demo again before judging. History may reset after a restart. Do not claim uninterrupted production hosting.

References: [Render Free](https://render.com/docs/free), [Blueprint spec](https://render.com/docs/blueprint-spec), [environment variables](https://render.com/docs/environment-variables), and [web service TLS and port binding](https://render.com/docs/web-services).

Local verification of the managed-proxy entrypoint: build a fresh seed using `FINGUARD_DATA` outside the repo and run `python -m finguard.bootstrap` in local mode; then run `python scripts/render_smoke.py --seed <seed-directory>`. The smoke result is in `artifacts/render-smoke-results.json`. This simulates trusted managed-proxy headers on a local HTTP connection; it does not prove a Docker image build, live Render routing or actual external certificate availability.
