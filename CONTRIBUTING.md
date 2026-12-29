# Contributing to LARA

Start with a small change and a concrete case that shows why it matters. For a suspected access or data leak, use the [private channel](SECURITY.md) before opening a public issue.

## Start a local workspace

From a checkout, use Python 3.12+ or a Python 3 installation with `uv`, Node.js 24 and npm. Run the following from the repository root.

```sh
python3 run.py --rules
```

Open [the workbench](http://127.0.0.1:8080/) and choose **Operator**. The rules profile exercises the synthetic cases without a model key. Use [local inference](docs/DEPLOYMENT.md#select-the-model) for changes that depend on model output. Keep personal settings in the ignored root `.env`. Keep deployment credentials, exported cases, customer data and local `.lara/` files out of commits, issues and screenshots.

For frontend development, run `python3 run.py --rules --port 8000` and start `npm run dev` from `frontend/` in another terminal. Open [the Vite workbench](http://localhost:3000/). The proxy sends API requests to port 8000. The packaged application serves both surfaces from FastAPI.

## Find the relevant code

| Change | Start here |
| --- | --- |
| Request, retrieval or approval | [Runtime guide and code map](docs/RUNTIME.md#code-map) |
| Permissions and graph routing | [Policy](backend/app/services/policy.py) and [Highways](backend/app/services/highways.py) |
| API or import schema | [Routes](backend/app/api/routes/), [schemas](backend/app/schemas/) and [generated contracts](contracts/) |
| Browser behaviour | [Feature screens](frontend/src/features/) and [design guide](docs/WORKBENCH_DESIGN.md) |
| Synthetic cases | [Sample workspace](data/examples/workspace.json), [fixtures](data/fixtures/) and [workspace guide](docs/WORKSPACES.md) |
| Deployment | [Configuration](.env.example), [launcher](run.py), [container](Dockerfile) and [Compose profiles](docs/DEPLOYMENT.md) |

## Prepare a change for review

Install the development tools in the virtual environment created by the launcher. Use `uv pip install --python .venv/bin/python -r requirements-dev.txt` with uv, or `.venv/bin/python -m pip install -r requirements-dev.txt` with pip. On Windows, substitute `py` and `.venv\Scripts\python.exe`.

```sh
.venv/bin/python -m ruff check backend/app scripts tests run.py
.venv/bin/python -m ruff format --check backend/app scripts tests run.py
.venv/bin/python -m scripts.export_contracts
git diff -- contracts/
(cd frontend && npm run lint && npm run format:check && npm run build)
```

Review generated changes when editing public schemas. Commit them alongside the implementation and any client changes. The exporter uses an isolated profile. For focused regression coverage, Python uses `.venv/bin/python -m pytest` and the browser project uses `npm test` in `frontend/`. The live sandbox requires separate infrastructure and explicit opt-in.

- **Server changes** should preserve authorization on collection, detail, export and review paths. Use synthetic records to demonstrate the permitted and denied cases.
- **Interface changes** should include the relevant desktop or narrow-screen view. Check keyboard focus, readable error text and how a decision appears without colour.
- **Dependency changes** should include their lock updates. Adjust the relevant `requirements*.in` file and run [the lock script](scripts/lock_dependencies.sh) with uv. Keep the [frontend notices](frontend/public/THIRD-PARTY-NOTICES.txt) current when changing shipped dependencies.
- **Pull requests** should target `main`, explain any migration or configuration steps and distinguish checks performed from work still outstanding. Use focused commits so reviewers can follow the change.

## Build and release

The [portable build workflow](.github/workflows/portable-build.yml) checks pull requests to `main` and pushes to `main`. It checks Python, contract drift, frontend style, TypeScript compilation, ZIP creation, both Compose profiles and the base image. It needs no model or deployment credentials. It does not run the application test suites or deploy services.

For same-repository pull requests, GitHub Actions retains a review ZIP for seven days. Check `REVISION` against the workflow checkout, which can be a temporary merge commit for a PR. Build a release from the intended committed revision using the [packaging guide](docs/README.md#package-a-clean-release) and [release checklist](checklists/RELEASE_AND_DEMO.md).
