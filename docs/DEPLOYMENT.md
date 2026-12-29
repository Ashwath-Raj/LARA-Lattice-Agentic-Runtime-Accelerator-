# Deploying LARA

The portable unit is one ASGI web process, a record store, a private attachment store and one inference profile. The production image serves the browser assets, so there is no separate frontend origin or model key in JavaScript. Every profile keeps the same case, approval and audit APIs.

## Choose a starting point

Already have a GitHub build? [Verify the ZIP or load the checked image](CI_CD.md#download-and-verify) before configuring the runtime. The prebuilt image contains the base drivers. Build from source for optional storage SDKs.

| Target | Start in the project root | Persistent state |
| --- | --- | --- |
| Laptop or single private host | `python3 run.py` | `.lara/` and the computer's Ollama installation |
| Laptop without inference | `python3 run.py --rules` | `.lara/` |
| Container on a single host | `docker compose up --build` | Named `lara-data` volume, rules by default |
| Container with local inference | `docker compose -f compose.yaml -f compose.local-ai.yaml up --build` | `lara-data` and `ollama-data` volumes |
| VM, on-premises platform or managed container service | Build the root `Dockerfile`, configure the environment and route HTTPS to `PORT` | Private persistent volume, or external SQL and object storage |

For a local source build use Node.js 24 with npm and Python 3.12+ or Python with `uv`. The ZIP includes browser assets. `python3 run.py --build-only` provisions the backend and prepares the workbench. `--refresh` reinstalls dependencies and rebuilds the UI, which requires Node. Use `py` and `.venv\Scripts\python.exe` on Windows. `run.py` deliberately binds to loopback. It reads `--port` or the shell variable `PORT`, default 8080.

The standalone container image defaults to `ENVIRONMENT=production`. Configure the private workspace and mandatory settings below before starting it. The loopback Compose profiles use `development` unless you supply `ENVIRONMENT`. This keeps the demo sign-in local by default.

The Compose profiles use Compose 2.24+ and publish the workbench on loopback only. `LARA_PORT` changes that host port. `scripts/deploy.sh` and `scripts/deploy.sh --local-ai` start the corresponding profiles detached. To stop, use `docker compose down` with the same `-f` arguments. Preserve volumes if you want to retain investigations and model files.

## Select the model

Use the [configuration template](../.env.example) for local development. Copy it to `.env` at the repository root or set process environment variables. The process environment takes precedence. Restart after a change. Use the host's secret store for keys on a shared service. Clear the previous endpoint and key when switching providers. Never put credentials in a browser variable, URL, build argument, case or repository.

| `LARA_MODEL_PROVIDER` | Configuration | Request |
| --- | --- | --- |
| `ollama` | Default for native launch. `LARA_MODEL` defaults to `gemma4:e2b-it-q4_K_M`. `LARA_MODEL_BASE_URL` defaults to `http://127.0.0.1:11434`. | Native `/api/chat`, with local catalogue lookup at `/api/tags` |
| `openai` | `LARA_MODEL` and `LARA_MODEL_API_KEY` for the default OpenAI endpoint. Override `LARA_MODEL_BASE_URL` for a compatible server, including the API prefix. A custom server may allow an empty key. | `/chat/completions` |
| `gemini` | `LARA_MODEL` and `LARA_MODEL_API_KEY`. Defaults to the Gemini OpenAI-compatible base URL. | `/chat/completions` |
| `anthropic` | `LARA_MODEL` and `LARA_MODEL_API_KEY`. Defaults to `https://api.anthropic.com/v1`. | `/messages` |
| `vertex` | Install the Google drivers, configure workload credentials, `GOOGLE_CLOUD_PROJECT`, `VERTEX_AI_LOCATION` and `LARA_MODEL`. | Google Gen AI adapter |
| `rules` | No model, network call or key. | Deterministic evidence checks and drafts |

If you are migrating a cloud profile, remove `LARA_USE_LIVE_VERTEX_AI` and `LARA_USE_LIVE_FIRESTORE`. They select the legacy drivers only if `LARA_MODEL_PROVIDER` or `LARA_REPOSITORY` respectively is unset. `--rules` explicitly disables model inference. It leaves your chosen records and attachment stores unchanged.

**Local inference.** With a running Ollama service, use `ollama list` to find the exact model tag. Use `ollama pull gemma4:e2b-it-q4_K_M` if you want the default model and have space. For the Compose overlay, `LARA_OLLAMA_MODEL` selects the download and service model. The overlay uses `http://ollama:11434` internally and clears the API key. Inside a container, `127.0.0.1` refers to that container. Point custom adapters at a reachable service address.

**OpenAI-compatible server.** For example, a local server without authentication can use this profile. Replace the model ID with the one your server exposes.

```dotenv
LARA_MODEL_PROVIDER=openai
LARA_MODEL_BASE_URL=http://127.0.0.1:1234/v1
LARA_MODEL=installed-model-id
LARA_MODEL_FORMAT=json_object
```

For OpenAI, Gemini or Anthropic, omit `LARA_MODEL_BASE_URL` to use the built-in address. Set the exact model ID and inject `LARA_MODEL_API_KEY` server-side. Remote endpoints receiving keys must use HTTPS. The adapter appends the request path to the base URL. A full completions URL will result in a duplicated path.

The default `json_schema` requests a structured result. Use `json_object` or `text` when needed for compatible endpoints. LARA still parses one JSON object and validates it. A normal model-driven case can use three specialist calls. A failed call, refusal, missing source or invalid result remains visible. There is no automatic paid fallback. Hosted pricing, retention terms and free quotas belong to the selected provider. Local inference and rules need no hosted quota.

**Data leaving the process.** The selected model can receive the request and excerpts of scoped evidence, including text extracted from attachments. Use synthetic data until you have reviewed the endpoint and its retention policy. `LARA_MODEL_MAX_CLASSIFICATION` defaults to `INTERNAL`. A user's clearance does not raise the configured model ceiling. The HTTP adapter ignores inherited proxy settings.

**Capacity.** Defaults are one concurrent inference workflow per process, 4,096 context tokens on Ollama, up to 768 generated tokens per HTTP call, a 120 second call timeout and a 420 second task budget. Match `LARA_MODEL_CONCURRENCY`, `LARA_MODEL_CONTEXT_SIZE`, `LARA_MODEL_MAX_TOKENS`, `LARA_MODEL_TIMEOUT_SECONDS` and `TASK_TIMEOUT_SECONDS` to available memory and endpoint limits. Give a cold model time to load. Avoid increasing concurrency on a small local device.

## Choose records and attachments separately

| Driver set | Native | Container build |
| --- | --- | --- |
| Base. SQLite, local files, HTTP inference | `python3 run.py` | `docker build -t lara .` |
| Portable. Adds PostgreSQL and S3-compatible storage | `python3 run.py --adapters portable` | `docker build --build-arg LARA_ADAPTERS=portable -t lara .` |
| Google. Adds Firestore, GCS and Vertex | `python3 run.py --adapters google` | `docker build --build-arg LARA_ADAPTERS=google -t lara .` |
| All drivers | `python3 run.py --adapters all` | `docker build --build-arg LARA_ADAPTERS=all -t lara .` |

Driver installation only makes the adapters available. Configure the following settings at runtime. For Compose, `LARA_ADAPTERS` in the shell or root `.env` selects the build argument. If a selected adapter package is missing, startup stops with the native install flag and container build argument for your combination. The driver check does not contact an external service. Credentials and network reachability still need validation on the target host.

- **SQLite and local files** use `LARA_REPOSITORY=sqlite`, `LARA_STORAGE=local` and `LARA_DATA_DIR`. Use a durable local filesystem and a single application instance. The image runs as `10001:10001` and needs write access to `/var/lib/lara` and a bounded temporary directory at `/tmp`. Keep the data directory private.
- **PostgreSQL** uses `LARA_REPOSITORY=postgres` and a private `DATABASE_URL` in PostgreSQL connection URI form. Grant the application a dedicated database or schema where it can create its records table and indexes. Configure transport encryption and backups for the destination.
- **S3** uses `LARA_STORAGE=s3`, a private `S3_BUCKET`, optional `S3_ENDPOINT_URL` and `S3_REGION`. Provide credentials via the AWS SDK credential chain. Grant read and write access to the `attachments/` prefix.
- **Firestore** uses `LARA_REPOSITORY=firestore` plus `GOOGLE_CLOUD_PROJECT` and `FIRESTORE_DATABASE`. **GCS** uses `LARA_STORAGE=gcs` plus `GOOGLE_CLOUD_PROJECT` and `GCS_BUCKET`. Use environment-provided workload credentials. Either adapter can be used independently.
- `memory` is ephemeral and unavailable in production. Changing a driver selects a different store. LARA does not copy existing cases or attachments to it.

## Before serving a private workspace

1. Allocate an empty store and a private file location. Avoid reusing local demo state. On infrastructure with an ephemeral filesystem, use external records and object storage. Start with one always-running replica. Queued work requires CPU time between HTTP requests.
2. Inject a unique `SECRET_KEY` with at least 32 characters. Generate one with `python3 -c "import secrets; print(secrets.token_urlsafe(48))"` in a private terminal. Keep the same secret across restarts and instances. Rotation invalidates existing session lookups.
3. Configure the following settings, adapting the public origin, storage and inference profile. The example starts with rules to avoid sending private records anywhere.

```dotenv
ENVIRONMENT=production
LARA_DEMO=false
COOKIE_SECURE=true
CORS_ALLOWED_ORIGINS=["https://workbench.example"]
LARA_REPOSITORY=postgres
LARA_STORAGE=s3
LARA_MODEL_PROVIDER=rules
GOBOXD_KILL_SWITCH=true
```

4. Supply `DATABASE_URL`, `S3_BUCKET` and the secret separately, or use a durable SQLite and local file volume. [Load a workspace and provision users](WORKSPACES.md) with the same configuration and driver set as the web process. Production rejects synthetic imports, demo login and in-memory storage.
5. Run the image or start `.venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8080 --no-access-log` behind a local reverse proxy. The image listens on all interfaces inside its container. Restrict network access to the proxy. Serve from the root path, preserve the Host header, terminate HTTPS, trust forwarded headers only from your proxy and reject unrecognised hosts. Use exact origins without a trailing slash. Keep cookies and API calls on the same origin.
6. Apply an appropriate request size limit, connection and login rate limits, resource limits, retention rules, log filtering and private backups at the deployment boundary. Write requests need a `Content-Length`. The default file limit is 10 MiB with a maximum of five files per request for an investigation. Check service identity permissions and verify restoration in a separate environment before admitting operational data.

## Operational checks

| Signal | Meaning |
| --- | --- |
| `GET /health/live` | The process responds. |
| `GET /health/ready` | The store is accessible and at least one active account belongs to an available workspace. A new private store returns 503 until provisioned. |
| Signed-in `GET /api/v1/health/runtime` | Model profile, store types, graph version and sandbox availability. Ollama is checked against its catalogue. Hosted models report configuration without spending tokens. |
| `X-Request-ID` and `X-Trace-ID` | Correlate API failures with logs. Use the case trace ID for the full investigation history. |

For development without an explicit secret, SQLite uses a generated key under `LARA_DATA_DIR/.session-key`. Other development profiles use a process-local key, so set a shared `SECRET_KEY` for sessions that must span restarts or processes. On Windows, assign the service account exclusive rights to the state directory.

For a local backup, stop the process and copy the complete private data directory together, including any SQLite sidecar files and uploads. Back up external records and objects at a consistent point. Keep model credentials and session secrets outside application exports. The case export is a review artifact and cannot restore a workspace.

During restart LARA recovers queued work. Interrupted model results are never presented as verified. Check any failed attempt and create a linked revision if required. When updating, preserve the previous image, driver settings and a restorable data snapshot. Avoid mixed application revisions sharing a store.

The optional [sandbox boundary](RUNTIME.md#optional-sandbox) starts disabled. Maintenance remains simulated in every profile.
