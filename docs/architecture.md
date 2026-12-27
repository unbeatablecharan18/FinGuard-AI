# Phase 1 architecture and agent contract

## Data flow

1. The database contains fictional onboarding profiles and chronologically generated transactions. The current transaction may be curated, historical or newly inserted into the synthetic environment.
2. The model computes 12 point-in-time numerical features. The transaction ID, generated outcome label and future transactions are not features.
3. The adaptive planner begins with screening and account profile. A screen flag, novelty, transaction burst, changes in device/city, shared recipient or a failed tool can trigger additional checks.
4. Each selected tool emits typed evidence, references, numeric facts, limitations and weighted signals. No tool changes account or transaction state.
5. The verifier checks every supplied reference exists, with an event time no later than the subject event. It does not establish real-world fraud or independently verify an identity.
6. The aggregator uses explicit rules to recommend review. The result is saved as immutable evidence JSON; review metadata is stored separately and can be recorded once.

## Tool inventory

| Tool | Trigger / purpose | Examples of output |
|---|---|---|
| model_screen | Mandatory | Model score, validation threshold, observed features |
| behavior_profile | Mandatory | Amount ratio, prior payments to recipient, history size |
| velocity | Concentrated activity, uncertainty or model corroboration | 1h / 24h counts, amount totals, transaction references |
| device_geo | City or device mismatch, uncertainty | Current and baseline device/city |
| recipient_network | Novel/shared recipients, uncertain screen or other discovered signals | Distinct senders, amounts, bounded graph edges |
| network_patterns | Recipient is a known synthetic account | Bounded directed loop within prior 24h |
| verify | Final required check | Evidence reference validity and chronology |

## Risk decision rules

Signals are not probabilities: amount deviation (20 or 35), novel recipient (12 when history is sufficient), transaction burst (16 or 32), device/city change (10, 15 or 33), shared recipient (16 or 34), circular transfer (38). Sum one weight per distinct signal code, cap at 100. Model flag is separate.

- Inconclusive: missing tool evidence, failed verification or exhausted budget.
- High: points >= 50, or points >= 32 and model flag is true.
- Medium: points >= 20 or model flag is true.
- Low: otherwise, with completed verification.

An incomplete agent never reports definitive low/high risk. Risk points, model score and verified chronology measure different things. Human review is required for medium, high and inconclusive cases. Neither an agent nor review endpoint can freeze an account or move funds.

## LLM planner controls

The optional compatible chat endpoint receives only the currently eligible tool names and concise structured synthetic signal summaries. The app validates the response against its allowlist. The LLM cannot introduce new tools, override evidence or decide the risk score. Mandatory steps execute directly. The planner can order eligible actions, while the policy can force necessary coverage. Timeouts, invalid output and unavailable endpoints fall back to an auditable deterministic policy. The trace records action choices and evidence results, not hidden reasoning.

## Phase 4 supervisor and intelligence

The supervisor retrieves a bounded snapshot of reviewed related cases and analyst evidence-quality feedback. It can schedule requested read-only checks after ordinary mandatory checks and before final verification. Prior decisions never add heuristic points or train the model. A transient failure can be retried once per tool, and a failed verification of source references or selected consistency fields can cause one bounded refresh of implicated tools. All attempts share the existing step budget; refreshed evidence is reverified. Unresolved evidence remains inconclusive.

The network specialist adds up to six chronological upstream internal-payment paths of at most two prior transfers plus the current transfer. This uses the same bounded point-in-time internal-transfer query; no funds or criminal relationships are inferred.

The assistant supports six read-only grounded query types plus help. Optional LLM intent selection is constrained to a fixed enum, after which the server queries actual records and renders factual claims with case/evidence IDs. No provider response can execute SQL, expand tool permissions or change a financial decision. The notifications table is written atomically with new high-risk/inconclusive investigation records.

## Specialist roles and production gap

A supervisor selects eligible tools and delegates execution to four specialists with disjoint capabilities and validated observation identities. Each role shares the same bounded investigation context. These are deterministic specialist workers with optional LLM-assisted supervisor selection, not independently reasoning LLM agents.

Public demo security and TLS deployment scaffolding are described in [deployment.md](deployment.md). This is a synthetic-only single-process demo, not production fraud infrastructure.
