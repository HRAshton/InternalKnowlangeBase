#!/usr/bin/env bash
# Only used by the trusted release job. Upload the exact archives tested in CI.
set -euo pipefail
IMAGE="ghcr.io/${GITHUB_REPOSITORY,,}"
candidate="candidate-${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}"
version="${TAG#v}"
[[ "$TAG" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]
mkdir -p release
declare -A digests
digest_for() {
    docker buildx imagetools inspect "$1" | awk '$1=="Digest:" && !seen {print $2; seen=1}'
}
for arch in amd64 arm64; do
    dir="artifacts/tested-image-$arch"
    (cd "$dir" && sha256sum -c SHA256SUMS)
    docker load -i "$dir/image.tar.gz"
    image_id="$(cat "$dir/image.id")"
    test "$(docker image inspect --format '{{.Id}}' context-engine:ci)" = "$image_id"
    test "$(docker image inspect --format '{{.Architecture}}' context-engine:ci)" = "$arch"
    test "$(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' context-engine:ci)" = "$GITHUB_SHA"
    test "$(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.version"}}' context-engine:ci)" = "$version"
    ref="$IMAGE:$candidate-$arch"
    docker tag context-engine:ci "$ref"
    docker push "$ref"
    digest="$(digest_for "$ref")"
    [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]]
    # Registry manifest must reference the exact tested image config.
    test "$(docker buildx imagetools inspect --raw "$IMAGE@$digest" | jq -er '.config.digest')" = "$image_id"
    digests[$arch]="$digest"
    cp "$dir/sbom.spdx.json" "release/sbom-$arch.spdx.json"
    docker image rm "$ref" context-engine:ci
done
docker buildx imagetools create -t "$IMAGE:$candidate" "$IMAGE@${digests[amd64]}" "$IMAGE@${digests[arm64]}"
digest="$(digest_for "$IMAGE:$candidate")"
[[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]]
docker buildx imagetools inspect --raw "$IMAGE@$digest" | jq -e \
    --arg amd "${digests[amd64]}" --arg arm "${digests[arm64]}" \
    '.manifests | length == 2 and any(.[]; .digest == $amd and .platform.os == "linux" and .platform.architecture == "amd64") and any(.[]; .digest == $arm and .platform.os == "linux" and .platform.architecture == "arm64")'
jq -n --arg source "$GITHUB_SHA" --arg version "$version" --arg image "$IMAGE" \
    --arg digest "$digest" --arg amd "${digests[amd64]}" --arg arm "${digests[arm64]}" \
    '{source_sha:$source,version:$version,image:$image,index_digest:$digest,platforms:{"linux/amd64":$amd,"linux/arm64":$arm}}' > release/release.json
(cd release && sha256sum release.json sbom-amd64.spdx.json sbom-arm64.spdx.json > SHA256SUMS)
{
    echo "image=$IMAGE"
    echo "digest=$digest"
    echo "amd64=${digests[amd64]}"
    echo "arm64=${digests[arm64]}"
} >> "$GITHUB_OUTPUT"
