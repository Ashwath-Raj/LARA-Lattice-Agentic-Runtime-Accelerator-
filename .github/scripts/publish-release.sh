#!/usr/bin/env bash
# Promote only the exact attested bytes. Do not extract packages or run packaged code.
set -euo pipefail
: "${GITHUB_REPOSITORY:?}" "${VERSION:?}" "${REVISION:?}" "${PREVIOUS:?}" "${BUILD_RUN:?}"
[[ "$GITHUB_REF" == refs/heads/main && "$REVISION" =~ ^[a-f0-9]{40}$ ]]
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ && "$BUILD_RUN" =~ ^[1-9][0-9]*$ ]]
[[ "$MANIFEST_DIGEST" =~ ^[a-f0-9]{64}$ ]]
repo="repos/$GITHUB_REPOSITORY"
root="$GITHUB_SERVER_URL/$GITHUB_REPOSITORY"
tag="v$VERSION"
marker="<!-- lara-delivery $REVISION $BUILD_RUN -->"
cd dist
echo "$MANIFEST_DIGEST  LARA-SHA256SUMS.txt" | sha256sum -c -
sha256sum LARA-portable.zip LARA-linux-amd64.tar.gz | cmp - LARA-SHA256SUMS.txt
files=(LARA-portable.zip LARA-linux-amd64.tar.gz LARA-SHA256SUMS.txt)
sha256sum "${files[@]}" | jq -Rn '
  [inputs | split("  ") | {name:.[1],digest:("sha256:" + .[0]),state:"uploaded"}]
  | sort_by(.name)' > expected.json

check_target() {
  test "$(gh api "$repo/releases/latest" --jq .tag_name)" = "$PREVIOUS"
  gh api "$repo/git/matching-refs/tags/$tag" --jq '.[].ref' > refs.txt
  if grep -Fxq "refs/tags/$tag" refs.txt; then
    echo "::error::Refusing to reuse an existing tag."
    exit 1
  fi
  current=$(gh api -H 'Accept: application/vnd.github.raw+json' \
    "$repo/contents/.github/release.json?ref=main" | jq -er '.version')
  test "$current" = "$VERSION"
}
check_target
gh api --paginate "$repo/releases?per_page=100" | jq -s --arg tag "$tag" '
  [ .[][] | select(.tag_name == $tag) ] | if length > 1 then error("Duplicate release") else .[0] end
' > draft.json
if [[ "$(jq -r '.id // empty' draft.json)" == "" ]]; then
  gh api -H 'Accept: application/vnd.github.raw+json' \
    "$repo/contents/docs/releases/$VERSION.md?ref=$REVISION" > notes.md
  test -s notes.md
  {
    echo
    echo "[Setup guide]($root/blob/$REVISION/README.md) · [Build and attestations]($root/actions/runs/$BUILD_RUN) · [Commit]($root/commit/$REVISION)"
    echo
    echo "$marker"
  } >> notes.md
  gh api --method POST "$repo/releases" -f tag_name="$tag" -f target_commitish="$REVISION" \
    -f name="LARA $VERSION" -F draft=true -F prerelease=false -F body=@notes.md > draft.json
fi

# Resume our own interrupted upload. Never replace a draft from another build or change an asset.
validate_draft() {
  jq -e --arg marker "$marker" --arg tag "$tag" --slurpfile expected expected.json '
    .draft and (.prerelease | not) and .author.login == "github-actions[bot]" and
    .target_commitish == env.REVISION and .tag_name == $tag and (.body | contains($marker)) and
    all(.assets[]; {name,digest,state} as $asset | $expected[0] | index($asset) != null)
  ' draft.json >/dev/null || { echo "::error::Unrelated draft or conflicting upload for $tag."; exit 1; }
}
validate_draft
id=$(jq -er .id draft.json)
for file in "${files[@]}"; do
  if ! jq -e --arg file "$file" 'any(.assets[]; .name == $file)' draft.json >/dev/null; then
    gh release upload "$tag" "$file" --repo "$GITHUB_REPOSITORY"
  fi
done
gh api "$repo/releases/$id" > draft.json
validate_draft
jq -e --slurpfile expected expected.json '
  ([.assets[] | {name,digest,state}] | sort_by(.name)) == $expected[0]' draft.json >/dev/null
check_target
gh api --method PATCH "$repo/releases/$id" -F draft=false -F prerelease=false -f make_latest=true \
  | jq -e '.draft == false and .prerelease == false and .target_commitish == env.REVISION' >/dev/null
for attempt in {1..10}; do
  latest=$(gh api "$repo/releases/latest" --jq .id)
  if [[ "$latest" == "$id" ]]; then break; fi
  echo "Waiting for Latest to resolve to $tag (attempt $attempt)."
  sleep 3
done
test "$latest" = "$id"
test "$(gh api "$repo/git/ref/tags/$tag" --jq .object.sha)" = "$REVISION"
echo "Published [LARA $VERSION]($root/releases/tag/$tag) as Latest from [build $BUILD_RUN]($root/actions/runs/$BUILD_RUN)." >> "$GITHUB_STEP_SUMMARY"
