# Continuous integration and delivery

[Build history](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/actions/workflows/portable-build.yml) · [Prepare a release draft](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/actions/workflows/prepare-release.yml) · [Release checklist](../checklists/RELEASE_AND_DEMO.md)

LARA delivers two installation formats on GitHub. The ZIP runs on machines with Python. The container export loads into a Linux AMD64 Docker engine without a separate registry. Deployment to an operational workspace remains a decision for the operator of that environment.

## What runs

| Trigger | Checks and outputs |
| --- | --- |
| Pull request or merge queue targeting `main` | Tests the proposed merge. **LARA quality gate** reports the combined result. |
| Push to `main` or manual build on `main` | Runs the same checks. Successful delivery signs the package digests and retains the ZIP, image and checksum file for 14 days. |
| Manual build on another branch | Exercises the same pipeline without signing or release permissions. |
| **Prepare release draft** on `main` | Verifies the current build. Choose **verify only** to rehearse without changing GitHub releases. |
| Stable GitHub release published | [Verify public downloads](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/actions/workflows/verify-release.yml) checks all five public files. Rerun manually with `latest` or a specific tag. |

The [CI workflow](../.github/workflows/portable-build.yml) keeps the build jobs independent so that one failed platform does not hide the others.

```mermaid
flowchart LR
    Runtime[Runtime and API] --> Gate{LARA quality gate}
    Adapters[Storage and AI adapters] --> Gate
    Image[Docker export and restart] --> Gate
    ZIP[Build one portable ZIP] --> Linux[Linux and Chrome]
    ZIP --> Mac[macOS]
    ZIP --> Windows[Windows]
    Linux --> Gate
    Mac --> Gate
    Windows --> Gate
    Gate -->|main only| Sign[Attest packages]
    Sign -->|manual| Draft[Verify and stage]
    Draft -->|maintainer publishes| Check[Check public downloads]
```

- **Runtime and API** runs actionlint, ShellCheck, Ruff, Python compilation and pytest. It checks generated contracts, version numbers, release notes and README download paths.
- **Adapters** installs the optional drivers together. A disposable PostgreSQL server uses a private Unix socket with TCP disabled. PostgreSQL and SQLite must agree on transaction rollback and concurrent decisions. S3, Firestore and model checks use fixtures. The suite needs no model weights or cloud credentials. It excludes the live sandbox.
- **Workbench** checks formatting and lint, runs Vitest and packages the committed tree. The [ZIP verifier](../scripts/verify_release.py) checks each entry and the recorded revision. All three installers consume the **same uploaded bytes** and verify the upload digest before extraction.
- **Native installation** runs the packaged launcher from a fresh path containing spaces. On Windows, macOS and Linux it checks the rules profile, opens a synthetic incident and confirms the operator session, route and pending draft survive a restart. Rebuilding the frontend during installation fails the check.
- **Chrome on Linux** signs in, submits a synthetic inspection, checks readings and traces the Verification path. It checks keyboard focus after closing the expanded map, runs axe and checks for overflow at desktop and phone widths. A browser failure can leave a synthetic screenshot on the run for three days.
- **Container** resolves the base and Ollama Compose profiles. It builds a non-root Linux AMD64 image, saves and reloads the export and recreates the running service on its temporary volume. The session must survive.

## Merging into main

GitHub requires an up-to-date pull request, including for administrators. The [branch rule](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/settings/branches) requires all eight GitHub Actions checks. They cover runtime, adapters, workbench, container, each of the three installers and **LARA quality gate**. The gate fails when a dependency fails or is skipped. Keep the required check names in sync when renaming jobs or changing runner labels.

[Auto-merge](../.github/workflows/auto-merge.yml) requests a merge commit when a writer opens, reopens or marks a same-repository PR ready for review against `main`. The enrollment job uses the standard pull request event and reads GitHub metadata without checking out contributor code or downloading PR artifacts. Drafts, forks and bot-authored submissions stay out of automatic enrollment. A maintainer can opt in a reviewed contribution using GitHub’s **Enable auto-merge** button.

GitHub waits for branch protection before merging. Squash and rebase merging are disabled so the original commits keep their identities. A failed check, conflict or outdated head can hold the merge. Fix the issue on the PR branch and let CI run again. Disable auto-merge on the PR to hold it for review. Ordinary pushes do not re-enable a manually disabled request.

A merge performed by GitHub Actions can suppress the usual push workflow. [Deliver auto-merged main](../.github/workflows/auto-merge-delivery.yml) checks the PR after successful CI or enrollment, reads the merge commit and requests a build only if it is still the tip of `main` and no build exists for that merge. The job accepts no checkout, cache or PR artifacts. Its Actions write permission is used to dispatch **Portable CI and delivery** on `main`. If delivery is interrupted, run that workflow manually on `main` before preparing a release.

Same-repository PRs retain a review ZIP for seven days. Fork PRs retain a ZIP for one day to support the installer checks. Treat all PR artifacts as untrusted. A PR's `REVISION` can refer to a temporary merge commit. Deploy only a verified build from `main`.

## Reproduce the checks

From a trusted checkout, install [development dependencies](../CONTRIBUTING.md). To test a trusted build on any supported platform, supply its full commit and original SHA-256. Use Python 3.12 or later.

```sh
python -m scripts.smoke_portable ../LARA-portable.zip --revision "$revision" --sha256 "$digest"
```

Add `--browser` for the [Chrome journey](../frontend/e2e/portable.mjs) after running `npm ci` in `frontend/`. Set `CHROME_BIN` if Chrome is outside `/usr/bin/google-chrome`. The smoke check runs code from the ZIP, installs dependencies in a temporary directory and starts its own loopback server. It does not use your workbench database.

For the [SQL and S3 checks](../tests/integration/test_portable_storage.py), install `requirements-portable.txt` alongside the development profile. On Linux, put the PostgreSQL server tools on your PATH and run the following as an ordinary user.

```sh
LARA_TEST_POSTGRES=1 python -m pytest -q tests/integration/test_portable_storage.py
```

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

1. Choose an unused version. Align the runtime, frontend package and lockfile, generated contracts, README links and `docs/releases/<version>.md`. See the [2.1.0 notes](releases/2.1.0.md).
2. Merge and wait for **Attest main builds and deliver checksums**. Open **Actions → Prepare release draft → Run workflow** on `main`. Leave the run ID empty to select the latest successful delivery of the current commit, or enter an exact numeric run ID.
3. Select **verify only** to rehearse. The summary shows the build, commit, hashes and whether the version is already in use. This path has read-only permissions and can check a build even when its version has already shipped.
4. Run again with **verify only** cleared to create a draft. The write job checks the two downloads against the digest of the verified checksum file, rechecks the branch and refuses an existing release, draft or tag. Review the draft assets, commit and notes against the [checklist](../checklists/RELEASE_AND_DEMO.md) before you publish.
5. Open **Verify public downloads** after publication. Its [verifier](../.github/workflows/verify-release.yml) fetches the ZIP, Docker archive, checksums and both source archives through public HTTPS links without download credentials. It verifies package attestations, SHA-256, release metadata, ZIP contents, image identity and both source trees against the tag commit. No downloaded code runs in this job.

From a checkout with the GitHub CLI, these commands run the read-only checks. The second command can also target a historical tag.

```sh
gh workflow run prepare-release.yml --ref main -f verify_only=true
gh workflow run verify-release.yml --ref main -f tag=latest
```

The [draft workflow](../.github/workflows/prepare-release.yml) never publishes. The draft and auto-merge jobs have repository contents write access. Both run without checking out application code. The delivery job alone requests identity-token and attestation writes and also runs without a checkout. A release is a portable distribution. Deployments to operational infrastructure remain under the workspace operator's control.

## Recovery

- **Check failed** — Inspect the failed job in the summary. Reproduce it locally or rerun a transient failure. Correct source problems on a branch. A failed or skipped platform check blocks signing.
- **Promotion failed** — If artifacts expired or `main` moved, build current `main` again. If a draft exists, inspect its target before proceeding. Leave published releases intact and use a fresh version for corrections.
- **Download verification failed** — Check the tag commit, failed URL and hash. Rerun for that exact tag after a transient network failure. Hold deployment if a digest or attestation differs and use the last verified release.
- **Deployment rollback** — Stop the affected service, retain the database and matching attachments, and restore the previous verified package with its configuration. Confirm storage compatibility and check liveness, readiness and a signed-in workflow before admitting traffic.
