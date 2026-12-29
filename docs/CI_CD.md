# Continuous integration and delivery

[Build history](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/actions/workflows/portable-build.yml) · [Prepare a release draft](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/actions/workflows/prepare-release.yml) · [Release checklist](../checklists/RELEASE_AND_DEMO.md)

LARA delivers two installation formats on GitHub. The ZIP runs on machines with Python. The container export loads into a Linux AMD64 Docker engine without a separate registry. Deployment to an operational workspace remains a decision for the operator of that environment.

## What runs

| Trigger | Checks and outputs |
| --- | --- |
| Pull request into `main` | Four read-only jobs check the proposed merge. Same-repository PRs get a review ZIP for seven days. Its `REVISION` can be a temporary merge commit. |
| Push to `main` or a manual build on `main` | The same checks run. Successful delivery adds an attestation for the ZIP and image and publishes their checksums. Download the three files from that run within 14 days. |
| Manual build on another branch | Runs checks without delivery or release permissions. |
| **Prepare release draft** dispatched on `main` | Verifies a successful delivery of the current `main` commit and stages its original files in an unpublished GitHub release. The maintainer decides when to publish. |

The [CI workflow](../.github/workflows/portable-build.yml) uses four jobs before delivery.

- **Runtime and API contracts** checks workflow syntax, the container verification script, locked Python packages, Ruff, Python compilation and pytest. It regenerates the API and workspace schemas, checks for drift and requires notes for the declared version.
- **Optional adapters** installs the portable and Google drivers together and exercises the API adapters with fixtures. The base job skips checks that need the optional Google SDK. This job runs those checks without external credentials.
- **Workbench** installs the frontend lockfile, checks lint and formatting, runs Vitest and builds TypeScript and Vite from the committed revision. The [verifier](../scripts/verify_release.py) checks archive membership, file sizes, SHA-256, the commit and matching frontend and OpenAPI versions.
- **Container** resolves Compose settings with and without the Ollama overlay. It builds a non-root base image, saves and reloads the export, starts an isolated Compose project on loopback and checks the workbench, readiness, demo sign-in and rules profile. It recreates the service on its temporary volume and verifies that the session persists. The job removes its own synthetic state.

The checks use synthetic records and local transports. They exclude the opt-in live sandbox suite and never pull model weights or require a production API key. They do not exercise live cloud stores or hosted inference.

## Download and verify

Choose a successful **Portable CI and delivery** run on `main`. Confirm that the delivery job passed. Individual jobs can upload artifacts before the full run finishes. Use all files from the same run.

| File | Purpose |
| --- | --- |
| `LARA-portable.zip` | Committed source, prebuilt browser assets, revision and manifest |
| `LARA-linux-amd64.tar.gz` | Loadable Linux AMD64 image tagged `lara:<full Git commit>` |
| `LARA-SHA256SUMS.txt` | SHA-256 of both files, in the format accepted by `sha256sum` |

With both downloads and the checksum file in one directory, run the following. If you downloaded only one asset, compare its digest with the corresponding line instead.

```sh
sha256sum -c LARA-SHA256SUMS.txt
```

Verify the build origin with a signed-in GitHub CLI that supports artifact attestations. Set `revision` to the full commit displayed by the successful workflow. Run these commands in Bash.

```sh
repo=Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-
revision=REPLACE_WITH_FULL_MAIN_COMMIT
for asset in LARA-portable.zip LARA-linux-amd64.tar.gz; do
  gh attestation verify "$asset" --repo "$repo" \
    --source-ref refs/heads/main --source-digest "$revision" \
    --signer-workflow "$repo/.github/workflows/portable-build.yml" \
    --deny-self-hosted-runners
done
```

The [archive verifier](../scripts/verify_release.py) can also check the ZIP's internal manifest from a trusted checkout using `python3 -m scripts.verify_release /path/to/LARA-portable.zip --revision "$revision"`. This catches incomplete or changed contents. Verify provenance separately before executing a download.

### Start the verified image

Load the container export. In the matching checkout or extracted `LARA/` directory, run the Compose command with the image tag printed by Docker. The example assumes the revision variable above and an archive in the parent directory.

```sh
docker image load --input ../LARA-linux-amd64.tar.gz
export LARA_IMAGE="lara:$revision"
docker compose -f compose.yaml -f compose.image.yaml up --no-build
```

The [image overlay](../compose.image.yaml) uses the loaded image and the same loopback development settings as the source build. In a clean checkout this starts rules mode. To include a private local model service, append `-f compose.local-ai.yaml` before `up`. The Ollama service downloads its model on first use. For a shared or production deployment, follow [the production guide](DEPLOYMENT.md#before-serving-a-private-workspace).

## Promote a checked build

1. Keep the version in `frontend/package.json` aligned with the runtime version and generated API contracts. Include `docs/releases/<version>.md` in the same PR. See the [2.1.0 notes](releases/2.1.0.md).
2. After merge, open the successful `main` delivery run. Copy the numeric run ID from its summary or URL. The run ID differs from the short run number.
3. In **Actions → Prepare release draft → Run workflow**, select `main` and enter that ID. The [draft workflow](../.github/workflows/prepare-release.yml) checks the source repository, workflow, branch, commit, completion status, both digests and attestations. It refuses an existing tag or release for that version.
4. Review the draft target, release notes and all three assets against the [checklist](../checklists/RELEASE_AND_DEMO.md). Publishing is a separate maintainer action. An existing draft stays tied to its selected commit even when `main` moves.

Only the delivery job requests attestation and identity-token writes. Only the manual draft job requests write access to repository contents. Neither job checks out application code. No long-lived deployment key is required.

## Recovery

For a failed check, inspect the first failed step and fix the source on a branch. Delivery requires all four jobs to succeed. If artifacts have expired, run a new build on `main` and verify its run ID. If a draft is already present, inspect it before taking further action. The workflow never overwrites tags or drafts.

For a deployment rollback, stop the affected service, retain its data, and load the previously verified package or image with its matching configuration. Check storage compatibility before reconnecting the service. Restore records and attachments together from an isolated backup if needed. Recheck liveness, readiness and a signed-in workflow before admitting traffic. Preserving a Compose volume avoids discarding local state.
