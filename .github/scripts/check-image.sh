#!/usr/bin/env bash
# Exercise the image export on a disposable GitHub-hosted runner, with no model.
set -euo pipefail

: "${GITHUB_SHA:?}" "${GITHUB_RUN_ID:?}" "${GITHUB_RUN_ATTEMPT:?}" "${RUNNER_TEMP:?}"
export LARA_IMAGE="lara:$GITHUB_SHA"
export LARA_PORT=18080 LARA_MODEL_PROVIDER=rules ENVIRONMENT=development
archive="$RUNNER_TEMP/LARA-linux-amd64.tar.gz"
cookies="$RUNNER_TEMP/lara-ci.cookies"
origin="http://127.0.0.1:$LARA_PORT"
compose=(docker compose --project-name "lara-ci-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
  -f compose.yaml -f compose.image.yaml)

docker build --tag "$LARA_IMAGE" \
  --label "org.opencontainers.image.revision=$GITHUB_SHA" \
  --label "org.opencontainers.image.source=$GITHUB_SERVER_URL/$GITHUB_REPOSITORY" .
docker image save "$LARA_IMAGE" | gzip -n -1 > "$archive"
docker image rm "$LARA_IMAGE"
docker image load --input "$archive"
test "$(docker image inspect --format '{{.Config.User}}' "$LARA_IMAGE")" = '10001:10001'
test "$(docker image inspect --format '{{.Os}}/{{.Architecture}}' "$LARA_IMAGE")" = 'linux/amd64'

remove_ci_stack() {
  rm -f "$cookies"
  # The run-specific project owns only ephemeral synthetic data.
  "${compose[@]}" down --volumes --timeout 10
}
trap remove_ci_stack EXIT
"${compose[@]}" up --no-build --wait --wait-timeout 100

curl --fail --silent --show-error --max-time 10 "$origin/health/live" | jq -e '.status == "alive"'
curl --fail --silent --show-error --max-time 10 "$origin/health/ready" | jq -e '.status == "ready"'
curl --fail --silent --show-error --max-time 10 "$origin/app/workbench" | grep -F '<div id="root">'
curl --fail --silent --show-error --max-time 10 --cookie-jar "$cookies" \
  --json '{"principal_id":"usr_operator_01"}' "$origin/api/v1/auth/demo-login" \
  | jq -e '.principal.principal_id == "usr_operator_01"'
curl --fail --silent --show-error --max-time 10 --cookie "$cookies" "$origin/api/v1/health/runtime" \
  | jq -e '.status == "ready" and .demo and .model.status == "rules_only" and
           .storage == "local" and .repository == "sqlite" and .sandbox == "disabled" and
           .maintenance == "simulated"'

# Re-create the process on the same volume. Its session and SQLite key must survive.
"${compose[@]}" up --no-build --force-recreate --wait --wait-timeout 100
curl --fail --silent --show-error --max-time 10 --cookie "$cookies" "$origin/api/v1/auth/me" \
  | jq -e '.principal_id == "usr_operator_01"'
