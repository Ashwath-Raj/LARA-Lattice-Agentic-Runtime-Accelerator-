# Inside an investigation

Every attempt has an initiating principal, one purpose, a task ID and a trace ID. The server checks authorization at each boundary. Specialist proposals can cite evidence and suggest review. They cannot choose a role, broaden a delegation, modify the graph or submit a request.

## From request to review

```mermaid
flowchart LR
  A[Identity and request] --> B[Plan]
  B --> C[Information Highway]
  C --> D[Scoped evidence]
  D --> E[Research]
  E --> F[Analysis]
  F --> G[Verification]
  G --> H{Outcome}
  H -->|Unresolved| I[Review or revise]
  I -->|Linked attempt| A
  H -->|Findings only| J[Completed case]
  H -->|Maintenance draft| K[Separate supervisor]
  K -->|Reject or expire| L[Close without action]
  K -->|Approve and recheck| M[Simulated receipt]
  M --> J
```

1. **Authenticate.** A successful sign-in sets an HttpOnly session cookie. A server-side session resolves the current account, credential version and workspace on each request. `X-Lara-Principal` can detect a stale tab. It cannot select an identity. Policy considers the role, tenant, project, department, clearance, purpose and resource.
2. **Plan.** The request identifies one incident or inspection and asset. The planner turns it into required and optional capabilities. Hardware control is outside the supported action set. Each attempt records the selected model profile and a deadline.
3. **Route.** The resolver finds permitted paths through the workflow graph. Missing required capabilities stop the investigation. Attachments add a required evidence path. Prior approved cases are only sought when requested.
4. **Retrieve.** Each source is checked against the active scope and route version. Imported partitions are checked against their manifest. The runtime matches the report, asset, effective procedure and maintenance records. It compares like measurements against explicit thresholds. Supporting uploads and approved summaries are context. They cannot establish a primary fact on their own.
5. **Delegate.** The orchestrator issues time-limited scopes for the task, principal, agent, purpose and permitted resources. Research cites records. Analysis separates possible explanations from facts and prepares a review recommendation. Verification receives the prior outputs and evidence for a separate pass. These are three specialist calls through one configured model, or a labelled rules-only workflow.
6. **Verify.** Structured output is validated server-side. The runtime checks citation coverage, the exact procedure revision, measurement consistency, reported values and units, the human review boundary and the verifier's decision. A pass indicates that the implemented checks passed. It cannot certify factual correctness or establish a root cause.
7. **Decide.** A findings-only case can complete directly. An eligible verified maintenance draft enters the approval queue. A different supervisor in the same work scope must provide a reason. Acceptance rechecks identity, graph version, route, memory dependencies and current permission. The decision, simulated receipt, final state and audit events commit together. Rejection closes the task without a receipt. The default review window is 24 hours.
8. **Trace.** Execution events carry task and trace IDs. **Export case** opens an authorized snapshot with a printable findings sheet and an evidence ledger. Print or save a PDF in the browser, or download the same snapshot as JSON with the full event trace. The report contains excerpts, and decision status reflects the export time. Reopen the case for a fresh decision status. An audit entitlement alone cannot reveal protected operational evidence. Corrections and linked attempts preserve the history of earlier work.

## Information Highways

[The resolver](../backend/app/services/highways.py) reads a tenant's versioned topology. It caches topology for up to 60 seconds by default and checks the version on reuse. It recomputes access decisions per request. Nodes and edges must both be available, authorized, current and relevant to the selected capabilities. Hidden sources receive a generic exclusion message.

The search starts at the selected workflow. It follows delegation, dependencies, skills and tool links and walks context edges back toward their sources. The visualization keeps the original data-flow directions. It avoids cycles and bounds traversal at five edges and 50 explored paths by default. A truncation is reported in the resolution.

| Default component | Weight | How a path earns it |
| --- | ---: | --- |
| Relevance | 35% | Required capabilities receive full weight. Optional capabilities receive 75% of it. |
| Trust | 25% | Lowest trust on the nodes and edges. |
| Freshness | 20% | Lowest remaining freshness. Expired or superseded resources are excluded. |
| Availability | 10% | Lowest declared availability along the path. |
| Cost efficiency | 10% | Decreases with estimated latency and hop count. |

For each capability, the highest-scoring permitted path wins. Ties prefer shorter paths and then stable node IDs. The selected graph is the union of winners. Alternatives, exclusions, missing capabilities and component scores remain inspectable. This score measures the route. It is unrelated to the probability that a model's answer is correct.

**Recorded route** shows the original decision subject to current visibility. **Resolve as…** applies the current user's permissions to the same work plan. An administrator can change availability with an explanation and a matching graph version. Doing so increments the version. A new resolution shows newly selected resources, how many nodes dropped out and which capabilities changed paths. It records a recheck event in the audit history without adding the viewer's extra resource names. The original route and evidence stay intact. The requester keeps their existing permissions.

API clients can select either `purpose=inspection_maintenance` or `purpose=incident_investigation` on the graph summary, node and edge endpoints. The default is incident investigation. Previewing a request checks access without reading protected records or running agents.

## Evidence and memory

- Each evidence item has a stable reference, source, location, classification and attribution. Where available it carries the effective revision, timestamp and integrity information. Retrieval uses registered sources and identifiers.
- Text, Markdown, JSON and text-bearing PDFs can supply excerpts. Images are available for human inspection. Scanned pages without text need a separately prepared transcript. A field note never replaces the registered report or procedure.
- Only the supervisor who approved eligible internal work may publish a bounded summary. It includes the asset, reviewed reading count and procedure reference. It excludes attachments, prompts, generated hypotheses and reviewer notes. The default retention is 30 days, configurable from 1 to 365. When an investigation requests prior cases, it can use the three newest eligible summaries for its asset, department and project. Expired or revoked memory is excluded from new retrieval. Revocation clears the reusable summary.
- Model context is bounded. The server omits ledger entries above the configured model classification ceiling. Type only information appropriate for the selected model into a free-text request.

## Failure and recovery

The store is authoritative for queued tasks. The worker claims an attempt atomically. A sweep runs at startup and every 30 seconds to reschedule queued work and check deadlines and approval expiry. Model failures, rate limits and missing evidence remain visible. Failed external calls do not trigger a different provider.

| Status | Next step |
| --- | --- |
| `NEEDS_INPUT` | Confirm the primary record, asset, units and current procedure. |
| `NEEDS_REVIEW` | Inspect unsupported claims, evidence coverage and the verifier's notes. |
| `FAILED` | Inspect the error, model configuration, capacity and deadline. |
| `BLOCKED_POLICY` | Resolve the permission or unsupported scope before making a separate authorized request. |
| `AWAITING_APPROVAL` | Wait for an independent supervisor. No receipt exists at this point. |
| `CANCELLED` or `EXPIRED` | Check the timeline for a cancellation, rejection or elapsed review window. |
| `COMPLETED` | Inspect findings. A simulated receipt exists only when a maintenance request was approved. |

An initiating user with current access can revise unresolved attempts, preserving the purpose, or run an eligible finished case again. Both operations create new task and trace IDs. Frontend submissions use an `Idempotency-Key` to handle uncertain delivery of an identical request.

## Pilot measures and evolution

[Measures](../backend/app/services/measures.py) use actual event timestamps from visible attempts. Evidence and package times start at case creation, so they include waiting in the queue. Review duration runs from approval request to decision. Missing milestones are omitted from medians. The report separates corrections, attempts containing policy denials, model requests, successful calls and provider-reported usage. Synthetic cases are identified. No savings or accuracy are inferred.

The [Evolution Lab](../backend/app/services/evolution.py) ties changes to prior traces. It supports four bounded strategies covering revision checks, a record index, maintenance history and routing freshness. A proposal records a parent version and a content hash. Evaluation compares protocol and authorization behavior against [fixed scenarios](../data/fixtures/evolution_cases.json). The gate requires all security checks, at least 80% functional success, a drop of at most five percentage points from baseline and the strategy-specific case. It does not score language quality. Promotion, rejection and rollback are explicit admin actions. A strategy cannot change policy, grant access or remove approvals.

## Optional sandbox

The gateway exposes a bounded numeric calculator locally. `POST /api/v1/tools/sandbox/run` is a separate optional integration for a provisioned goboxd service. `GOBOXD_KILL_SWITCH=true` is the default. The web process does not host a compiler or execute submitted programs.

For a private deployment, isolate goboxd on a dedicated host with resource limits, restricted networking and no application or storage credentials. Configure an authenticated HTTPS endpoint via `GOBOXD_BASE_URL` and `GOBOXD_INTERNAL_AUTH_TOKEN`. Supply a private CA and the paired client certificate and key paths where required. Register exact reviewed UTF-8 source hashes in `GOBOXD_PROGRAMS` as a JSON map from lowercase SHA-256 digest to `py3`, `c` or `cpp`. Only then disable the kill switch. Live execution also needs a permitted active task route, valid inputs and the registered language. Restore the kill switch and restart to disable the integration. Neither the sandbox nor the calculator can authorize maintenance.

## Code map

| Concern | Entry points |
| --- | --- |
| Browser | [React source](../frontend/src), [design notes](WORKBENCH_DESIGN.md) |
| HTTP and sessions | [FastAPI](../backend/app/main.py), [authentication dependencies](../backend/app/core/dependencies.py), [OpenAPI](../contracts/openapi.yaml) |
| Authorization | [Policy](../backend/app/services/policy.py), [task visibility](../backend/app/services/access.py), [approvals](../backend/app/services/approvals.py) |
| Workflow | [Planner](../backend/app/services/planning.py), [orchestrator](../backend/app/services/orchestrator.py), [state transitions](../backend/app/services/workflow.py) |
| Evidence and inference | [Retrieval](../backend/app/services/retrieval.py), [specialists](../backend/app/agents/specialists.py), [provider adapters](../backend/app/adapters/models.py) |
| Storage and tools | [Repositories](../backend/app/repositories), [file adapters](../backend/app/adapters/storage.py), [tool gateway](../backend/app/tools/gateway.py) |
