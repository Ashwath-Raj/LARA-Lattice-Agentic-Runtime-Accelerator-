# LARA · Product brief

<!-- impeccable:product-schema 1 -->

## Platform

web

## Product purpose

LARA helps an operations team answer three questions about an incident or inspection.

1. Which records can I use, and which procedure applies to this asset?
2. What do the recorded measurements support, and what remains uncertain?
3. Who is allowed to review the proposed maintenance request?

An investigation covers one report and one asset. Its output is a set of findings with references, a visible verification outcome and, when requested and eligible, a maintenance draft. A separate supervisor decides on that draft. The application simulates submission and has no interface for operating machinery or dispatching work.

## Users

| Role | Decisions and responsibilities |
| --- | --- |
| Operator | Select a registered incident or inspection, attach context, inspect findings and request a review. |
| Supervisor | Review work in scope, explain an acceptance or rejection and manage eligible summaries for reuse. |
| Runtime administrator | Inspect policy, manage resource availability and decide on evaluated strategy changes. |
| Auditor | Follow permitted traces and inspect pilot measures. Access to audit events alone does not grant access to underlying case evidence. |

The [workspace guide](docs/WORKSPACES.md) describes how people receive individual accounts, roles, clearance and work scope. The one-click identity selector is for local synthetic demonstrations.

## Investigation workflow

- **Intake.** An operator selects a purpose and source record. The planner identifies required and optional capabilities for this request. Missing evidence or unsupported actions remain visible.
- **Information Highways.** The resolver checks the identity, task purpose, graph nodes and edges before retrieval. It compares eligible paths using relevance, trust, freshness, availability and estimated cost. A later viewer can resolve the plan under current permissions without changing the recorded route.
- **Research, Analysis and Verification.** Three specialists work in sequence with task-specific access and a deadline. Research cites the records. Analysis separates measurements from possible explanations. Verification and server checks examine citations, procedure revision, readings, units and human review requirements. A verified case can still have an unknown cause.
- **Review.** A supervisor other than the requester can accept or reject a verified draft. The server rechecks current authority and dependencies before simulated acceptance. A new attempt preserves earlier work under its own trace.
- **Learning.** Approved summaries have a scope, an expiry and a revocation path. Evolution Lab links a signal to a bounded strategy change. Administrators can evaluate, reject, promote or roll back a version. The protocol checks evaluate supported behaviours and authorization, without estimating model accuracy.

See the [recorded case walkthrough](docs/screens/README.md) and [runtime guide](docs/RUNTIME.md) for the two example cases and their implementation.

## Operating boundaries

- Role and attribute checks apply to resource discovery, retrieval, delegated work, tools, case views, exports and review. Model output cannot expand those rights.
- A single server-selected model profile handles inference. Model failures remain visible. Switching providers is an operator decision. Rules mode performs deterministic processing without inference.
- A local numeric calculator is available through the tool gateway. An optional [isolated execution service](docs/RUNTIME.md#optional-sandbox) starts disabled and requires separate infrastructure and registered programs.
- Audit events record decisions and execution steps under tenant, actor, task and trace identifiers. The application only appends events. Control of the database and backups remains a separate trust boundary.
- Evolution can change revision checks, record indexing, maintenance history use or routing freshness. It cannot modify the permission model, tenant boundaries or approval requirement.

## Stack

| Layer | Implementation |
| --- | --- |
| Interface | React, TypeScript, Vite, Bright Lattice CSS and SVG routes with a list alternative |
| Runtime | FastAPI, versioned HTTP API, persistent task queue and typed contracts |
| Storage | SQLite with private files by default, optional PostgreSQL, S3-compatible storage, Firestore and Google Cloud Storage |
| Models | Ollama for native local inference, OpenAI-compatible completions, Gemini, Anthropic or Vertex AI |

The [deployment guide](docs/DEPLOYMENT.md) covers direct launches, Compose and container hosting. Google Cloud is optional.

## Bright Lattice

The workbench uses colour to show what a component does. Blue indicates orchestration, cyan indicates evidence routes, lilac indicates specialists, and magenta marks an authority boundary. Green accompanies a verified state. Orange draws attention to a pending decision. Each status also has a label or symbol.

The accessibility target is WCAG 2.2 AA. Preserve keyboard access, visible focus, readable contrast and a reduced-motion path. Use the [design reference](DESIGN.md), [workbench notes](docs/WORKBENCH_DESIGN.md), [tokens](tokens/lara-design-tokens.json) and [application CSS](frontend/src/styles/tokens.css) when changing the interface.

The [original artwork](assets/), [visual reference](references/provided-visual-reference.png) and [project archive](docs/history/README.md) preserve the design and buildathon history.
