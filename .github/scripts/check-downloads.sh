#!/usr/bin/env bash
# Verify public URLs anonymously. Never unpack a download into the checkout or run it.
set -euo pipefail
: "${GITHUB_REPOSITORY:?}" "${RUNNER_TEMP:?}" "${RELEASE_TAG:?}"
dist=$(mktemp -d "$RUNNER_TEMP/lara-downloads-XXXXXX")
repo="repos/$GITHUB_REPOSITORY"
semver='^v[0-9]+\.[0-9]+\.[0-9]+$'
if [[ "$RELEASE_TAG" == latest ]]; then
  gh api "$repo/releases/latest" > "$dist/release.json"
else
  [[ "$RELEASE_TAG" =~ $semver ]] || { echo 'Expected latest or vX.Y.Z'; exit 1; }
  gh api "$repo/releases/tags/$RELEASE_TAG" > "$dist/release.json"
fi
tag=$(jq -er .tag_name "$dist/release.json")
[[ "$tag" =~ $semver && ( "$RELEASE_TAG" == latest || "$tag" == "$RELEASE_TAG" ) ]]
git fetch --depth=1 --no-tags origin "refs/tags/$tag"
revision=$(git rev-parse --verify 'FETCH_HEAD^{commit}')
if [[ -n "${PUBLISHED_SHA:-}" && "$PUBLISHED_SHA" != "$revision" ]]; then
  echo "::error::The release tag moved after publication."
  exit 1
fi

download() {
  curl -q --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
    --retry 4 --retry-all-errors --connect-timeout 15 --max-time 150 --retry-max-time 300 \
    --output "$dist/$1" "https://github.com/$GITHUB_REPOSITORY/$2"
  echo "Downloaded $1"
}
for file in LARA-portable.zip LARA-linux-amd64.tar.gz LARA-SHA256SUMS.txt; do
  download "$file" "releases/download/$tag/$file"
done
download "$tag.zip" "archive/refs/tags/$tag.zip"
download "$tag.tar.gz" "archive/refs/tags/$tag.tar.gz"

# Check the README's moving links as well as the pinned URLs. Historical tags
# still have five permanent downloads but should never be compared to Latest.
if [[ "$(gh api "$repo/releases/latest" --jq .tag_name)" == "$tag" ]]; then
  for file in LARA-portable.zip LARA-linux-amd64.tar.gz LARA-SHA256SUMS.txt; do
    download "latest-$file" "releases/latest/download/$file"
    cmp "$dist/$file" "$dist/latest-$file"
  done
  echo "All three Latest links matched the versioned files." >> "$GITHUB_STEP_SUMMARY"
fi

for file in LARA-portable.zip LARA-linux-amd64.tar.gz; do
  gh attestation verify "$dist/$file" --repo "$GITHUB_REPOSITORY" \
    --signer-workflow "$GITHUB_REPOSITORY/.github/workflows/portable-build.yml" \
    --source-ref refs/heads/main --source-digest "$revision" --deny-self-hosted-runners
done
python -m scripts.verify_downloads "$dist" --revision "$revision"
{
  echo "### Verified [$tag](https://github.com/$GITHUB_REPOSITORY/releases/tag/$tag)"
  printf 'Five public downloads matched commit %s. Both package attestations passed.\n' "$revision"
  echo
  echo '| Asset | Bytes | SHA-256 |'
  echo '| --- | ---: | --- |'
  jq -r '.assets[] | "| \(.name) | \(.size) | `\(.digest | sub("^sha256:";""))` |"' "$dist/release.json"
} >> "$GITHUB_STEP_SUMMARY"
