<p align="center">
  <img src="frontend/public/lara.svg" width="72" height="72" alt="">
</p>

<h1 align="center">LARA</h1>
<p align="center"><strong>Lattice Agentic Runtime Accelerator</strong></p>
<p align="center">
  <a href="https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/releases/latest"><img src="https://img.shields.io/github/v/release/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-?color=4B43F5&amp;logo=github&amp;labelColor=101014" alt="Latest LARA release notes"></a>
  <a href="https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/releases/latest/download/LARA-portable.zip"><img src="https://img.shields.io/badge/download-portable%20ZIP-08775C?labelColor=101014" alt="Download the latest LARA portable ZIP"></a>
  <a href="https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/releases/latest/download/LARA-linux-amd64.tar.gz"><img src="https://img.shields.io/badge/Docker-linux%2Famd64-036997?logo=docker&amp;logoColor=white&amp;labelColor=101014" alt="Download the latest LARA Linux AMD64 Docker image"></a>
  <a href="https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/actions/workflows/portable-build.yml"><img src="https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/actions/workflows/portable-build.yml/badge.svg?branch=main" alt="CI and delivery on main"></a>
  <a href="https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/actions/workflows/prepare-release.yml"><img src="https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/actions/workflows/prepare-release.yml/badge.svg?branch=main" alt="Automatic releases"></a>
  <a href="https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/actions/workflows/verify-release.yml"><img src="https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/actions/workflows/verify-release.yml/badge.svg" alt="Public download verification"></a>
</p>

<p align="center">
  <a href="#downloads">Downloads</a> ·
  <a href="#start-locally">Installation</a> ·
  <a href="docs/screens/README.md">Workbench tour</a> ·
  <a href="docs/RUNTIME.md">Architecture</a> ·
  <a href="docs/DEPLOYMENT.md">Deployment</a> ·
  <a href="contracts/openapi.yaml">API</a> ·
  <a href="docs/CI_CD.md">Builds and releases</a> ·
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

LARA helps operations teams investigate incidents and review inspections. It traces each finding to records the requester can access, compares readings with the current procedure and sends eligible maintenance drafts to a separate supervisor.

Run locally with **Ollama, SQLite and private files**, or try the sample cases without a model. No cloud account or API key is required. Maintenance requests are simulated. LARA cannot dispatch work or control equipment.

**Workbench tour** · [Trace one specialist’s path](docs/screens/highways.png), [compare readings with review thresholds](docs/screens/case.png) and [filter investigations by workflow](docs/screens/queue.png). Collapse the sidebar to give the map more room.

## Downloads

For the latest published build, download the [portable ZIP](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/releases/latest/download/LARA-portable.zip), [Docker image](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/releases/latest/download/LARA-linux-amd64.tar.gz) or [checksums](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/releases/latest/download/LARA-SHA256SUMS.txt). The versioned links below follow this checkout and become available when its release is published.

<!-- release-links:start -->
**[LARA 2.1.0](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/releases/tag/v2.1.0)** · [Release notes](docs/releases/2.1.0.md) · [Latest release](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/releases/latest)

| Download | What you get | Installation |
| --- | --- | --- |
| [LARA-portable.zip](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/releases/download/v2.1.0/LARA-portable.zip) | Python launcher and compiled workbench | [Windows](#windows) · [macOS](#macos) · [Linux](#linux) |
| [LARA-linux-amd64.tar.gz](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/releases/download/v2.1.0/LARA-linux-amd64.tar.gz) | Docker image with Python, base dependencies and the workbench | [Docker on Linux AMD64](#docker) |
| [LARA-SHA256SUMS.txt](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/releases/download/v2.1.0/LARA-SHA256SUMS.txt) | SHA-256 checksums for both packages | [Verify your download](#verify-your-download) |
| [Source ZIP](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/archive/refs/tags/v2.1.0.zip) · [Source tar.gz](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/archive/refs/tags/v2.1.0.tar.gz) | Tagged source code without compiled browser assets | [Build from source](#build-from-source) |
<!-- release-links:end -->

[![The LARA workbench showing a completed inspection, a pending incident review and the local Gemma runtime](docs/screens/workbench.png)](docs/screens/README.md)

## Start locally

1. Save your [package and checksums](#downloads) in a new, writable folder. Open a terminal there and [check the download](#verify-your-download).
2. Follow the instructions for [Windows](#windows), [macOS](#macos), [Linux](#linux) or [Docker](#docker). Each starts in **rules mode** with synthetic data. You can add [local AI](#local-ai) later.
3. Open **[127.0.0.1:8080](http://127.0.0.1:8080/)**, select **Operator** and [follow a sample case](#follow-a-case).

### Verify your download

Run the command for your platform. For Docker, replace the ZIP filename with `LARA-linux-amd64.tar.gz`. Compare the result with the hash beside your filename in `LARA-SHA256SUMS.txt`, ignoring letter case. If the hashes differ, stop and download the files again.

| Platform | SHA-256 command |
| --- | --- |
| Windows PowerShell | `(Get-FileHash .\LARA-portable.zip -Algorithm SHA256).Hash` |
| macOS Terminal | `shasum -a 256 LARA-portable.zip` |
| Linux terminal | `sha256sum LARA-portable.zip` |

You can also [verify the GitHub attestations](docs/CI_CD.md#download-and-verify) using the build and commit linked in the [release you downloaded](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/releases).

### Run directly with Python

The **portable ZIP** needs Python 3.12+ with `venv`, or Python 3 with [uv](https://docs.astral.sh/uv/getting-started/installation/) to provision 3.12. The first launch creates `.venv/` and downloads pinned Python packages. The ZIP includes the compiled browser app, so you can skip Node.js and npm.

#### Windows

If you need Python 3.12, get the [Python install manager](https://www.python.org/downloads/windows/) and run `py install 3.12`. Open PowerShell in the folder with the [verified ZIP](#verify-your-download).

```powershell
py -3.12 -m zipfile -e .\LARA-portable.zip .
Set-Location .\LARA
py -3.12 run.py --rules
```

#### macOS

On Apple silicon or Intel, check `python3 --version` in Terminal. Install [Python for macOS](https://www.python.org/downloads/macos/) if you need 3.12 or later. Start in the folder with the [verified ZIP](#verify-your-download).

```sh
python3 -m zipfile -e LARA-portable.zip .
cd LARA
python3 run.py --rules
```

#### Linux

Check `python3 --version`. On Ubuntu 24.04, `sudo apt install python3 python3-venv` provides Python and virtual environments. If your Python 3 version is older than 3.12, install [uv](https://docs.astral.sh/uv/getting-started/installation/) too. Start in the folder with the [verified ZIP](#verify-your-download).

```sh
python3 -m zipfile -e LARA-portable.zip .
cd LARA
python3 run.py --rules
```

#### Open and restart LARA

Open [127.0.0.1:8080](http://127.0.0.1:8080/) and select **Operator**. If port 8080 is busy, append `--port 8714` to the launch command and open [port 8714](http://127.0.0.1:8714/).

Press **Ctrl+C** to stop. To restart, run just the final command for your platform from the extracted `LARA` folder. Your records and attachments stay in `.lara/`.

### Docker

Use a [Docker engine](https://docs.docker.com/get-started/get-docker/) running **Linux AMD64** containers. On ARM64, use the portable ZIP or [build from source](#build-from-source). From the folder with the [verified image archive](#verify-your-download), run the following in a POSIX shell. Docker restores the tag for the exact build commit.

```sh
image=$(docker image load --input LARA-linux-amd64.tar.gz | awk '/^Loaded image: lara:[0-9a-f]+$/ {print $3}')
docker run --rm --init --pull=never \
  -p 127.0.0.1:8080:8080 \
  -e ENVIRONMENT=development -e LARA_MODEL_PROVIDER=rules \
  -v lara-demo:/var/lib/lara \
  "${image:?Expected a LARA image tag}"
```

Open [127.0.0.1:8080](http://127.0.0.1:8080/) and select **Operator**. Press **Ctrl+C** to stop. Repeat `docker run` to reuse the `lara-demo` volume. These settings enable demo sign-in on loopback. Follow the [private deployment guide](docs/DEPLOYMENT.md#before-serving-a-private-workspace) before serving other users.

### Local AI

Stop LARA with **Ctrl+C**. Install and start [Ollama](https://ollama.com/download), then run these commands from the extracted `LARA` folder. On Windows use `py -3.12 run.py` for the second command.

```sh
ollama pull gemma4:e2b-it-q4_K_M
python3 run.py
```

To reuse a model, find its tag with `ollama list` and set `LARA_MODEL` in a root `.env` file. See [model configuration](docs/DEPLOYMENT.md#select-the-model) for hosted providers and [Compose with a preloaded image](docs/CI_CD.md#start-the-verified-image) for containerized Ollama.

### Build from source

Extract a [source archive](#downloads) and open the folder containing `run.py`. For a native build, install [Python](#run-directly-with-python) and Node.js 24 with npm. Run `python3 run.py --rules` or `py -3.12 run.py --rules` on Windows. The launcher builds the browser app on first use and when its sources change.

With Docker Compose 2.24+, choose one of these commands from the same folder. Docker handles the Python and Node.js dependencies. The Ollama option downloads the selected model on first use.

```sh
# Rules mode
docker compose up --build
```

```sh
# Local AI with a private Ollama service
docker compose -f compose.yaml -f compose.local-ai.yaml up --build
```

Open [the workbench](http://127.0.0.1:8080/) and select **Operator**. Compose keeps records in the `lara-data` volume.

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
