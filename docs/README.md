# LARA documentation

## Portable application

| I want to… | Read |
| --- | --- |
| Open the workbench or demonstrate a case | [Quickstart](../README.md) and [offline tour](../PREVIEW.html) |
| Understand the Information Highways, specialists and human review | [Runtime and governance](RUNTIME.md) |
| Set up local or hosted AI, choose a store or deploy a container | [Deployment](DEPLOYMENT.md) |
| Import operational records and create separate accounts | [Workspace setup](WORKSPACES.md) and [input contract](../contracts/workspace.schema.json) |
| Integrate a client | [OpenAPI JSON](../contracts/openapi.json) or [YAML](../contracts/openapi.yaml) |
| Work on the interface | [Bright Lattice](../DESIGN.md), [workbench design](WORKBENCH_DESIGN.md), [running workbench](screens/workbench.png) and [route map](screens/highways.png) |

## Development from a checkout

Run commands from the project root. `python3 run.py --build-only` builds the React application and prepares Python packages. To work on the frontend with live reloading, start `python3 run.py --port 8000` in one terminal, then `cd frontend` and `npm run dev` in another. Open [the Vite origin](http://localhost:3000/). The development proxy forwards `/api/v1` to loopback port 8000. Set `LARA_DEV_SERVER` in the Vite shell to change that target.

For local backend development, install `requirements-dev.txt` in `.venv`. The development profile includes Ruff and the Python test tools without a cloud SDK. The provider-specific checks use the optional driver packages when present. The default fixtures use a temporary file directory, synthetic data, rules and an in-memory store. The dedicated VM checks are opt-in.

The TypeScript production build writes to `backend/app/static`. Use `python3 run.py --build-only` to refresh the source fingerprint. `npm run lint` and `npm run format:check` in `frontend/` check the source tree. Python linting uses the project [Ruff configuration](../pyproject.toml). `scripts/lock_dependencies.sh` refreshes the independent Python lock profiles with uv.

Update typed endpoint schemas alongside the client. Run `.venv/bin/python -m scripts.export_contracts` to regenerate the three public contract files. The exporter uses an isolated, in-memory profile without accessing configured workspaces or model services. The built-in interactive API reference is available at `/docs` in development only.

## Package a clean release

With Python 3.12+, Git and Node.js 24 installed, commit the intended changes and run `python3 -m scripts.package_release ../LARA-portable.zip`. Use an unused output path. This builds the browser app in an isolated copy of HEAD, includes a `REVISION` file and prints a SHA-256 checksum. The generated `MANIFEST.json` records the byte length and SHA-256 digest of every other file in the ZIP. The package contains tracked sources, the fresh static build and this release metadata. Review tracked content before sharing. Uncommitted edits, local data, model weights and installed dependencies stay outside the archive. The recipient extracts `LARA/` and starts `python3 run.py`. Python packages are still installed on first use. Node is only needed to rebuild the frontend.

## Original design and project history

The [product brief](../PRODUCT.md), [Information Highways specification](04_INFORMATION_HIGHWAYS_SPEC.md), [interface specification](08_UX_FLOW_AND_SCREEN_SPEC.md) and [evolution proposal](05_EVOLUTION_ENGINE_SPEC.md) explain the design intent. The numbered planning documents, earlier implementation reports and [original Google Cloud pack](history/GOOGLE_CLOUD_BUILD_PACK.md) with its [historical manifest](history/GOOGLE_CLOUD_MANIFEST.json) preserve the buildathon context. Their schedules, provider restrictions, account references, API examples and acceptance claims apply to that earlier build.

[Old staging and sandbox files](history/cloud/) and [former frontend review scripts](history/frontend/) are kept for reference. They may depend on specific machine paths, credentials or privileged host settings. They are outside the portable build and launch process. Use only the current deployment guide for this branch.

Browser dependencies and font attribution are listed in the [third-party notices](../frontend/public/THIRD-PARTY-NOTICES.txt). Refresh these notices when changing the corresponding package versions.
