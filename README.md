<p align="center">
  <img src="frontend/public/lara.svg" width="72" height="72" alt="">
</p>

<h1 align="center">LARA</h1>
<p align="center"><strong>Lattice Agentic Runtime Accelerator</strong></p>
<p align="center">
  <a href="https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/actions/workflows/portable-build.yml"><img src="https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/actions/workflows/portable-build.yml/badge.svg?branch=main" alt="CI and delivery on main"></a>
</p>

<p align="center">
  <a href="#start-locally">Quickstart</a> ·
  <a href="docs/screens/README.md">Workbench tour</a> ·
  <a href="docs/RUNTIME.md">Architecture</a> ·
  <a href="docs/DEPLOYMENT.md">Deployment</a> ·
  <a href="contracts/openapi.yaml">API</a> ·
  <a href="docs/CI_CD.md">Builds and releases</a> ·
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

LARA helps operations teams investigate incidents and review inspections. It traces each finding to records the requester can access, compares readings with the current procedure and sends eligible maintenance drafts to a separate supervisor.

Run the whole workbench locally with **Ollama, SQLite and private files**. No cloud account or API key is required. Maintenance requests are simulated. LARA cannot dispatch work or control equipment.

[![The LARA workbench showing a completed inspection, a pending incident review and the local Gemma runtime](docs/screens/workbench.png)](docs/screens/README.md)

## Start locally

For a prebuilt download, choose a successful [main build](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/actions/workflows/portable-build.yml?query=branch%3Amain). Follow the [verification and installation guide](docs/CI_CD.md#download-and-verify) for the portable ZIP or Linux AMD64 container. To build from source, use one of the following options.

**With Docker Compose 2.24+**, run this command from the project root to explore the seeded cases using deterministic rules and zero model calls.

```sh
docker compose up --build
```

**With local AI**, use the following command instead. It starts a private Ollama service and downloads the selected model on first use.

```sh
docker compose -f compose.yaml -f compose.local-ai.yaml up --build
```

Open [127.0.0.1:8080](http://127.0.0.1:8080/) and select **Operator**. Demo sign-in is for synthetic data on loopback. A fresh workspace includes source records and identities. Your investigation history starts empty.

### Run directly with Python

Use Python 3.12+ or Python 3 with `uv` to provision 3.12. A source checkout also needs Node.js 24 and npm. The [packaged ZIP](docs/README.md#package-a-clean-release) includes the compiled browser app.

```sh
# With Ollama running, pull the default model if needed.
ollama pull gemma4:e2b-it-q4_K_M
python3 run.py
```

To use an installed model, check `ollama list` and set `LARA_MODEL` in a root `.env`. For a model-free run, use `python3 run.py --rules`. On Windows, substitute `py` for `python3`.

The launcher prepares `.venv`, installs pinned dependencies and builds changed browser sources. First use needs access to package registries. Use `--port 8714` to change the port. Stop with Ctrl+C. Native records persist under `.lara/` and Compose uses a named volume.

## Follow a case

1. **Collect evidence.** Choose **Start investigation → Inspection review**. Select `INS-204` on pump `P-204`, attach the [sample field note](data/examples/inspection-note.md) and clear **Prepare a maintenance request**.
2. **Inspect the findings.** Follow Research, Analysis and Verification through the [case](docs/screens/case.png). Check the procedure revision, units, citations and unresolved questions. A revision creates a linked attempt. **Export case** offers a printable report, PDF through the print dialog and a JSON evidence bundle.
3. **Compare access.** Start incident `INC-204` with maintenance preparation enabled. Open **Information Highways**. Inspect the recorded route, then switch to **Supervisor** and resolve the same plan again.
4. **Review the draft.** When verification passes, a different supervisor can accept or reject the request with a reason in **Approvals**. Inspect the decision in **Audit Trail**. An accepted request produces a simulated receipt.

## Information Highways

LARA checks the nodes and edges a request can use before retrieving evidence. It ranks permitted paths by relevance, trust, freshness, availability and cost. The graph and list show selected routes, alternatives and missing capabilities.

| Operator · recorded route | Supervisor · current route |
| --- | --- |
| [![Operator route with 11 selected nodes](docs/screens/recorded.png)](docs/screens/recorded.png) | [![Supervisor comparison showing two additional permitted nodes](docs/screens/compare.png)](docs/screens/compare.png) |
| Maya used 11 nodes for the incident draft. | Ravi can see 13, including the vendor contract and simulated request tool. |

These captures use the same synthetic incident. Resolving the route again leaves the original evidence and approval requirements intact. [Inspect the routing rules](docs/RUNTIME.md#information-highways) or [walk through all 16 screens](docs/screens/README.md). For an offline tour, open [PREVIEW.html](PREVIEW.html) from a checkout or extracted ZIP.

## Configure your installation

| Component | Local default | Options |
| --- | --- | --- |
| Inference | Native Ollama or explicit rules mode | OpenAI-compatible chat completions, Gemini, Anthropic or Vertex AI |
| Records | SQLite | PostgreSQL or Firestore |
| Attachments | Private local directory | S3-compatible storage or Google Cloud Storage |
| Application | React and TypeScript served by FastAPI | Run directly, in Compose or as a non-root container on a host of your choice |

Choose one model profile on the server. LARA never switches providers automatically. Hosted models may receive request text and scoped evidence. Review the [configuration template](.env.example) and [deployment guide](docs/DEPLOYMENT.md) before introducing credentials or private records.

## Explore the project

- [Runtime and governance](docs/RUNTIME.md) explains delegation, verification, human review, approved memory and versioned strategies in Evolution Lab.
- [Workspace setup](docs/WORKSPACES.md) covers importing records, provisioning roles and revoking accounts.
- [API contracts](contracts/) include OpenAPI in JSON and YAML and the workspace import schema.
- [Bright Lattice](DESIGN.md) and [workbench design](docs/WORKBENCH_DESIGN.md) document the visual language and accessibility choices.
- [Documentation index](docs/README.md) links the development setup, release procedure and original buildathon archive.

[Contribute](CONTRIBUTING.md) · [Report a security concern privately](SECURITY.md) · [Review the release checklist](checklists/RELEASE_AND_DEMO.md)
