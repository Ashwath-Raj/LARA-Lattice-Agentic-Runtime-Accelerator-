# LARA · Lattice Agentic Runtime Accelerator

LARA helps an operations team investigate an incident or review an inspection. It finds records the requester can use, checks readings against the current procedure and prepares a traceable recommendation. A separate supervisor decides whether to approve a **simulated** maintenance request. LARA cannot dispatch work or control equipment.

[Start locally](#start-locally) · [Deploy and configure models](docs/DEPLOYMENT.md) · [Load a workspace](docs/WORKSPACES.md) · [How it works](docs/RUNTIME.md) · [OpenAPI](contracts/openapi.yaml)

![LARA overview showing a completed local Gemma inspection and a separate pending review](docs/screens/workbench.png)

Open [PREVIEW.html](PREVIEW.html) from a checkout or extracted release for an offline tour. It includes desktop and mobile screens, both investigation outcomes and the original design assets.

## Start locally

Use Python 3.12 or newer, or an existing Python 3 installation with `uv` available to provision 3.12. A **source checkout** also needs Node.js 24 and npm. The packaged ZIP includes the compiled workbench. Run commands from the project root. On Windows use `py` in place of `python3`.

1. Start Ollama and check `ollama list`. The default model is `gemma4:e2b-it-q4_K_M`. If needed, download it with `ollama pull gemma4:e2b-it-q4_K_M` or set `LARA_MODEL` in a root `.env` to a compatible installed model.
2. Run `python3 run.py`. The launcher prepares `.venv`, installs pinned packages, builds changed UI sources and starts the app on loopback. The first install requires access to the package registries.
3. Open [127.0.0.1:8080](http://127.0.0.1:8080/) and choose **Operator**. Use `--port 8714` to change the port. Stop with Ctrl+C. Your records and files persist in `.lara/`.

**No model installed?** Run `python3 run.py --rules` to explore both workflows with explicit deterministic evidence rules. This mode makes zero inference calls. LARA never silently switches providers. Native local AI requires no cloud account, API key or external database.

## Follow a case

1. Choose **Start investigation → Inspection review**. Select `INS-204` on `P-204`. You can attach the [sample field note](data/examples/inspection-note.md). Clear **Prepare a maintenance request** for a findings-only review.
2. Open **Findings**, **Evidence**, **Specialists** and **Timeline**. Check the readings, their units, the effective procedure revision, uncertainty and original record references. **Needs review** preserves unresolved questions. A revised attempt gets a linked trace. Choose **Export case** for a printable report, a PDF via the print dialog or the full JSON evidence bundle.
3. Open **Information Highways**. Inspect the recorded route, select a node or use the list. Compare it with a fresh resolution under your current identity. The original route stays intact.
4. Start an **Incident investigation** for `INC-204` with maintenance preparation enabled. Once verification passes, switch to **Supervisor** to inspect the draft in **Approvals**. Rejection and simulated acceptance both record the decision.
5. Use **Audit Trail** to follow a trace or see pilot measures. A **Runtime admin** can inspect policy and resource availability, evaluate a proposed strategy in **Evolution Lab**, and explicitly promote or roll back eligible changes.

![Recorded Information Highway showing scoped sources, three specialists and permitted capabilities](docs/screens/highways.png)

The screenshots show local runs on synthetic data. A fresh install seeds the source records and identities. The investigation history starts empty. Model output and verification outcomes can vary.

## Run in containers

From the repository root with Docker Compose 2.24 or later, choose one of these profiles.

| Command | Profile |
| --- | --- |
| `docker compose up --build` | Workbench, SQLite, private volume and deterministic rules by default |
| `docker compose -f compose.yaml -f compose.local-ai.yaml up --build` | Adds a private Ollama service and downloads the selected model once |

Both bind to [127.0.0.1:8080](http://127.0.0.1:8080/). Demo identity selection is for local synthetic work only. Use the [deployment guide](docs/DEPLOYMENT.md) before sharing a service or processing private data.

## Work on LARA

- [Architecture and workflow](docs/RUNTIME.md) covers the policy checks, retrieval, agent handoffs, human review, memory and strategy limits.
- [Workspace guide](docs/WORKSPACES.md) covers the JSON import format, account provisioning and updates.
- [Deployment guide](docs/DEPLOYMENT.md) covers OpenAI-compatible completions, Gemini, Anthropic, optional Google adapters, PostgreSQL and S3-compatible storage.
- [Bright Lattice](DESIGN.md) and the [workbench design notes](docs/WORKBENCH_DESIGN.md) describe the visual system.
- [Documentation index](docs/README.md) separates the current app from the historical buildathon plans and cloud deployment records.

The browser and the versioned API share one FastAPI origin. `frontend/` holds the React and TypeScript app. `backend/app/` holds the Python runtime. See the [JSON contract](contracts/openapi.json) or [YAML contract](contracts/openapi.yaml) for the API. Start with [the configuration template](.env.example) and keep secrets on the server.
