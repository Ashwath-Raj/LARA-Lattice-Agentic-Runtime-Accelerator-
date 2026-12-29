#!/usr/bin/env bash
# Only this trusted script is checked out. Never execute the generated branch with this token.
set -euo pipefail
: "${GITHUB_SHA:?}" "${GITHUB_REPOSITORY:?}" "${NEXT:?}" "${VERSION:?}" "${PULL:?}" "${DIGEST:?}"
repo="repos/$GITHUB_REPOSITORY"
workflow="$repo/actions/workflows/portable-build.yml"
branch="release/lara-v$NEXT-${GITHUB_SHA:0:12}"
root="$GITHUB_SERVER_URL/$GITHUB_REPOSITORY"
[[ "$NEXT" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ && "$PULL" =~ ^[1-9][0-9]*$ ]]
DIGEST="${DIGEST#sha256:}"
[[ "$DIGEST" =~ ^[a-f0-9]{64}$ && "$GITHUB_REF" == refs/heads/main ]]
echo "$DIGEST  release-tree.json" | sha256sum -c -

# Constrain the read-only planner's payload to the nine expected regular files.
base_tree=$(gh api "$repo/git/commits/$GITHUB_SHA" --jq '.tree.sha')
jq -e --arg base "$base_tree" '
  (keys == ["base_tree","tree"]) and .base_tree == $base and
  ([.tree[].path] | sort) == ([
    ".github/release.json", "PREVIEW.html", "README.md", "backend/app/core/config.py",
    "contracts/openapi.json", "contracts/openapi.yaml", "docs/releases/\(env.NEXT).md",
    "frontend/package-lock.json", "frontend/package.json"
  ] | sort) and all(.tree[];
    (keys == ["content","mode","path","type"]) and .mode == "100644" and
    .type == "blob" and (.content | type == "string"))' release-tree.json >/dev/null

still_current() {
  if [[ "$(gh api "$repo/git/ref/heads/main" --jq .object.sha)" != "$GITHUB_SHA" ]]; then
    echo "Main advanced. Its next delivery will pick up PR #$PULL."
    exit 0
  fi
  test "$(gh api "$repo/releases/latest" --jq .tag_name)" = "v$VERSION"
}
still_current
gh api --paginate "$repo/releases?per_page=100" --jq '.[].tag_name' > versions.txt
gh api "$repo/git/matching-refs/tags/v$NEXT" --jq '.[].ref' > tags.txt
if grep -Fxq "v$NEXT" versions.txt || grep -Fxq "refs/tags/v$NEXT" tags.txt; then
  echo "::error::Version v$NEXT already has a tag, draft or release."
  exit 1
fi

tree=$(gh api --method POST "$repo/git/trees" --input release-tree.json --jq .sha)
head=$(gh api "$repo/git/matching-refs/heads/$branch" |
  jq -r --arg ref "refs/heads/$branch" '.[] | select(.ref == $ref) | .object.sha')
if [[ -z "$head" ]]; then
  head=$(jq -n --arg message "chore(release): prepare LARA $NEXT for PR #$PULL" \
    --arg tree "$tree" '{message:$message,tree:$tree,parents:[env.GITHUB_SHA]}' |
    gh api --method POST "$repo/git/commits" --input - --jq .sha)
  gh api --method POST "$repo/git/refs" -f ref="refs/heads/$branch" -f sha="$head" --silent
fi
# A retry may only reuse an identical commit. Never force-update any existing branch.
gh api "$repo/git/commits/$head" | jq -e --arg tree "$tree" '
  .tree.sha == $tree and [.parents[].sha] == [env.GITHUB_SHA]' >/dev/null

# Dispatch explicitly because PR events created by GITHUB_TOKEN can require manual approval.
# Check the actual head, without any write or signing steps, before creating a protected PR.
run=$(gh api --method POST -H 'X-GitHub-Api-Version: 2026-03-10' \
  "$workflow/dispatches" -f ref="$branch" --jq '.workflow_run_id')
[[ "$run" =~ ^[1-9][0-9]*$ ]]
echo "Checking $head in $root/actions/runs/$run"
while true; do
  result=$(gh api "$repo/actions/runs/$run")
  jq -e --arg branch "$branch" --arg sha "$head" '
    .event == "workflow_dispatch" and .path == ".github/workflows/portable-build.yml" and
    .head_branch == $branch and .head_sha == $sha and .head_repository.full_name == env.GITHUB_REPOSITORY
  ' <<< "$result" >/dev/null
  if [[ "$(jq -r .status <<< "$result")" == completed ]]; then
    jq -e '.conclusion == "success"' <<< "$result" >/dev/null || {
      echo "::error::Version checks did not pass. See $root/actions/runs/$run."
      exit 1
    }
    break
  fi
  sleep 12
done
still_current
test "$(gh api "$repo/git/ref/heads/$branch" --jq .object.sha)" = "$head"
number=$(gh api "$repo/pulls?state=all&base=main&head=${GITHUB_REPOSITORY%/*}:$branch" \
  --jq '.[0].number // empty')
if [[ -z "$number" ]]; then
  number=$(gh api --method POST "$repo/pulls" -f base=main -f head="$branch" \
    -f title="chore(release): LARA $NEXT" \
    -f body="Updates the runtime, frontend, OpenAPI contracts, release notes and README downloads for #$PULL. [All platform checks]($root/actions/runs/$run) passed on this exact commit. The signed main build will publish v$NEXT." \
    --jq .number)
fi
[[ "$number" =~ ^[1-9][0-9]*$ ]]
echo "Release PR $root/pull/$number"
# GitHub may still be calculating mergeability immediately after PR creation.
for attempt in {1..12}; do
  pr=$(gh api "$repo/pulls/$number")
  jq -e --arg head "$head" '
    .state == "open" and .draft == false and .base.ref == "main" and
    .user.login == "github-actions[bot]" and .head.repo.id == .base.repo.id and .head.sha == $head
  ' <<< "$pr" >/dev/null
  if jq -e '.mergeable_state == "clean"' <<< "$pr" >/dev/null; then break; fi
  echo "Branch protection reports $(jq -r .mergeable_state <<< "$pr") (attempt $attempt)."
  sleep 5
done
still_current
# The API enforces branch protection and rejects a head that changed since CI.
merged=$(gh api --method PUT "$repo/pulls/$number/merge" -f sha="$head" -f merge_method=merge |
  jq -er 'select(.merged == true) | .sha')
[[ "$merged" =~ ^[0-9a-f]{40}$ ]]
echo "Merged [version PR #$number]($root/pull/$number) after [CI]($root/actions/runs/$run)." >> "$GITHUB_STEP_SUMMARY"
# The workflow token's merge can suppress the normal push event.
if [[ "$(gh api "$repo/git/ref/heads/main" --jq .object.sha)" == "$merged" ]]; then
  count=$(gh api "$workflow/runs?branch=main&head_sha=$merged" --jq '.total_count')
  if [[ "$count" == 0 ]]; then
    gh api --method POST "$workflow/dispatches" -f ref=main
  fi
fi
