# LARA documentation

## Portable application

| I want to… | Read |
| --- | --- |
| Open the workbench or demonstrate a case | [Quickstart](../README.md), [screen tour](screens/README.md) and [offline tour](../PREVIEW.html) |
| Understand the Information Highways, specialists and human review | [Runtime and governance](RUNTIME.md) |
| Set up local or hosted AI, choose a store or deploy a container | [Deployment](DEPLOYMENT.md) |
| Import operational records and create separate accounts | [Workspace setup](WORKSPACES.md) and [input contract](../contracts/workspace.schema.json) |
| Verify a build, run an exported container or prepare a release | [CI and delivery](CI_CD.md) and [release checklist](../checklists/RELEASE_AND_DEMO.md) |
| Integrate a client | [OpenAPI JSON](../contracts/openapi.json) or [YAML](../contracts/openapi.yaml) |
| Work on the interface | [Bright Lattice](../DESIGN.md), [workbench design](WORKBENCH_DESIGN.md), [running workbench](screens/workbench.png) and [route map](screens/highways.png) |

## Development from a checkout

See the [contribution guide](../CONTRIBUTING.md) for a code map, review workflow and build checks. Use [private reporting](../SECURITY.md) for security concerns.

Run commands from the project root. `python3 run.py --build-only` builds the React application and prepares Python packages. To work on the frontend with live reloading, start `python3 run.py --port 8000` in one terminal, then `cd frontend` and `npm run dev` in another. Open [the Vite origin](http://localhost:3000/). The development proxy forwards `/api/v1` to loopback port 8000. Set `LARA_DEV_SERVER` in the Vite shell to change that target.

For local backend development, install `requirements-dev.txt` in `.venv`. The development profile includes Ruff and the Python test tools without a cloud SDK. The provider-specific checks use the optional driver packages when present. The default fixtures use a temporary file directory, synthetic data, rules and an in-memory store. The dedicated VM checks are opt-in.

The TypeScript production build writes to `backend/app/static`. Use `python3 run.py --build-only` to refresh the source fingerprint. `npm run lint` and `npm run format:check` in `frontend/` check the source tree. Python linting uses the project [Ruff configuration](../pyproject.toml). `scripts/lock_dependencies.sh` refreshes the independent Python lock profiles with uv.

Update typed endpoint schemas alongside the client. Run `.venv/bin/python -m scripts.export_contracts` to regenerate the three public contract files. The exporter uses an isolated, in-memory profile without accessing configured workspaces or model services. The built-in interactive API reference is available at `/docs` in development only.

## Package a clean release

With Python 3.12+, Git and Node.js 24 installed, commit the intended changes and run `python3 -m scripts.package_release ../LARA-portable.zip`. Use an unused output path. This builds the browser app in an isolated copy of HEAD, includes a `REVISION` file and prints a SHA-256 checksum. The generated `MANIFEST.json` records the byte length and SHA-256 digest of every other file in the ZIP. The package contains tracked sources, the fresh static build and this release metadata. Review tracked content before sharing. Uncommitted edits, local data, model weights and installed dependencies stay outside the archive. The recipient extracts `LARA/` and starts `python3 run.py`. Python packages are still installed on first use. Node is only needed to rebuild the frontend.

To check your local package, use `python3 -m scripts.verify_release ../LARA-portable.zip --revision "$(git rev-parse HEAD)"`. For a GitHub build, use the [delivery guide](CI_CD.md) to verify provenance and download the image or ZIP.

## Original design and project history

The [product brief](../PRODUCT.md) and the original [Information Highways](history/buildathon/04_INFORMATION_HIGHWAYS_SPEC.md), [interface](history/buildathon/08_UX_FLOW_AND_SCREEN_SPEC.md) and [evolution](history/buildathon/05_EVOLUTION_ENGINE_SPEC.md) proposals explain the design intent. The [project archive](history/README.md) preserves the buildathon documents and earlier integration reports. For current requirements, use the [runtime](RUNTIME.md) and [deployment](DEPLOYMENT.md) guides.

Browser dependencies and font attribution are listed in the [third-party notices](../frontend/public/THIRD-PARTY-NOTICES.txt). Refresh these notices when changing the corresponding package versions.
