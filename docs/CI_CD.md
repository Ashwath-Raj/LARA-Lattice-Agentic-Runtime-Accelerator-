# Continuous integration and delivery

[Build history](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/actions/workflows/portable-build.yml) · [Release history and recovery](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/actions/workflows/prepare-release.yml) · [Release checklist](../checklists/RELEASE_AND_DEMO.md)

LARA delivers two installation formats on GitHub. The ZIP runs on machines with Python. The container export loads into a Linux AMD64 Docker engine without a separate registry. Deployment to an operational workspace remains a decision for the operator of that environment.

## What runs

| Trigger | Checks and outputs |
| --- | --- |
| Pull request or merge queue targeting `main` | Tests the proposed merge. **LARA quality gate** reports the combined result. |
| Push to `main` or manual build on `main` | Runs the same checks. Successful delivery signs the package digests and retains the ZIP, image and checksum file for 14 days. |
| Manual build on another branch | Exercises the same pipeline without signing or release permissions. |
| **Release LARA** after signed delivery | Checks the version PR, publishes verified packages as Latest and validates the public downloads. Manual runs default to read-only verification. |
| Stable GitHub release published | [Verify public downloads](https://github.com/Ashwath-Raj/LARA-Lattice-Agentic-Runtime-Accelerator-/actions/workflows/verify-release.yml) checks the five versioned files and the three current download aliases. Rerun manually with `latest` or a specific tag. |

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
    Sign --> Plan{Release state}
    Plan -->|Ordinary PR| Version[Update versions and links]
    Version --> Branch[Full CI and protected version PR]
    Branch -->|Merged| Gate
    Plan -->|Version PR| Draft[Verify attestations and upload]
    Draft --> Latest[Publish as Latest]
    Latest --> Check[Check public downloads]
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

A merge performed by GitHub Actions can suppress the usual push workflow. [Deliver auto-merged main](../.github/workflows/auto-merge-delivery.yml) uses the PR number from the event when available and retries the commit and branch lookups while GitHub indexes the merge. It requests a build only for a bot merge that still heads `main` and has no push or manual build. The job accepts no checkout, cache or PR artifacts. Its Actions write permission is used to dispatch **Portable CI and delivery** on `main`. If delivery is interrupted, run that workflow manually on `main` to resume delivery.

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

Every ordinary PR merged into `main` starts an automatic stable release. It uses the repository’s built-in GitHub token. The last job of **Portable CI and delivery** on protected `main` sends its run ID directly to the [release workflow](../.github/workflows/prepare-release.yml). Its job summary links to the requested run. The release workflow waits for the build to report success before processing any merge. This also covers builds started by GitHub Actions after automatic merges.

### Choose the version

Use the PR title and commit messages to describe the change. The [version calculator](../scripts/release_version.py) takes the highest applicable change. A single maintainer label overrides detection. Conflicting version labels stop the release until corrected.

| Change | Example | Override | Starting at 2.1.0 |
| --- | --- | --- | --- |
| Breaking change | `feat(api)!: replace the export format` or a `BREAKING CHANGE:` footer | `semver:major` | 3.0.0 |
| Backwards-compatible feature | `feat(ui): filter the queue by asset` | `semver:minor` | 2.2.0 |
| Fix, documentation, CI or other maintenance | `fix: preserve the selected case` | `semver:patch` | 2.1.1 |

The calculator also accepts `BREAKING-CHANGE:` and reads breaking-change lines in the PR description. Use a draft while deciding on the title or label. Leave version files to the workflow.

### From merge to download

1. The [planner](../scripts/plan_release.py) reads the first-parent history after the last processed merge in [release state](../.github/release.json). It selects the oldest outstanding PR. When several PRs arrive together the next successful delivery continues from that point. Bot version PRs advance the record without triggering another bump.
2. The [version job](../.github/scripts/release-pr.sh) stages nine files on a dedicated branch. These cover the frontend package and lockfile, runtime, OpenAPI JSON and YAML, preview title, release state, release notes and pinned README links. The demo seed version stays independent.
3. The job opens a protected version PR. It checks the repository, author, base, exact head and workflow paths before requesting execution of the PR checks. It waits for the PR workflow to succeed before requesting a merge commit for that head. A changed head, outdated base or unsatisfied branch rule prevents the merge. The repository allows Actions to create PRs. Authorizing a workflow run is separate from submitting a PR review. The release job never submits approval reviews or bypasses branch protection.
4. The new `main` commit goes through platform tests and signing. The release job verifies the merge tree, the delivery run, SHA-256 manifest and both GitHub attestations. It uploads the original files to a draft. [Publication](../.github/scripts/publish-release.sh) checks all three uploaded digests before setting the release to **Latest**. Existing tags and unrelated drafts are never overwritten.
5. The workflow calls [Verify public downloads](../.github/workflows/verify-release.yml) directly. The verifier checks the two packages, checksum file and both source archives against the tag commit. It also compares the three moving `releases/latest/download` links in the README with the pinned bytes. Downloads use anonymous HTTPS. No downloaded code runs.

Only the delivery job requests identity-token and attestation writes. The version and publishing jobs check out just their respective scripts from protected `main`. PR artifacts are never promoted. Deployment to an operational workspace remains under the operator’s control.

### Rehearsal and recovery

Choose **Actions → Release LARA → Run workflow** on `main`. The default **verify only** mode checks the signed packages without making changes. To resume the queue after fixing a problem, clear **verify only**. The optional run ID must match a successful delivery of the current `main` commit. To repeat the public checks independently, select **Verify public downloads** with `latest` or a stable tag.

```sh
gh workflow run prepare-release.yml --ref main -f verify_only=true
gh workflow run verify-release.yml --ref main -f tag=latest
```

- **Check failed** — Inspect the failed job in the summary. Reproduce it locally or rerun a transient failure. Correct source problems on a branch. A failed or skipped platform check blocks signing. If GitHub delayed the PR lookup, rerun **Deliver auto-merged main**. If the final dispatch failed, rerun the failed job in **Portable CI and delivery**.
- **Version PR blocked** — Inspect the PR’s failed checks. For a confirmed transient failure, rerun those checks first, then rerun the failed job in **Release LARA**. It verifies the original head and waits for the required results. A changed branch or mismatched tree stops the retry.
- **Promotion failed** — Rerun the failed jobs of the original release workflow to resume an interrupted upload from the same build. A conflicting draft, changed asset or existing tag needs maintainer investigation. Leave published releases intact and use a fresh version for corrections.
- **Download verification failed** — Check the tag commit, failed URL and hash. Rerun for that exact tag after a transient network failure. Hold deployment if a digest or attestation differs and use the last verified release.
- **Deployment rollback** — Stop the affected service, retain the database and matching attachments, and restore the previous verified package with its configuration. Confirm storage compatibility and check liveness, readiness and a signed-in workflow before admitting traffic.
