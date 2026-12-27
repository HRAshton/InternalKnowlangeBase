#!/usr/bin/env bash
# Promote only the signed and attested multiarch index. Never overwrite immutable tags.
set -euo pipefail
version="${TAG#v}"
series="${version%.*}"
[[ "$TAG" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]
[[ "$DIGEST" =~ ^sha256:[0-9a-f]{64}$ ]]
digest_for() {
    docker buildx imagetools inspect "$1" | awk '$1=="Digest:" && !seen {print $2; seen=1}'
}
immutable() {
    local tag="$1" existing output
    if output="$(docker buildx imagetools inspect "$IMAGE:$tag" 2>&1)"; then
        existing="$(printf '%s\n' "$output" | awk '$1=="Digest:" && !seen {print $2; seen=1}')"
        test "$existing" = "$DIGEST" || { echo "Immutable image tag already points elsewhere: $tag"; exit 1; }
    else
        # Distinguish a missing manifest from authentication/transport failures.
        if ! grep -Eqi 'manifest unknown|not found|name unknown|manifest_unknown' <<< "$output"; then
            printf '%s\n' "$output" >&2
            exit 1
        fi
        docker buildx imagetools create -t "$IMAGE:$tag" "$IMAGE@$DIGEST"
    fi
    test "$(digest_for "$IMAGE:$tag")" = "$DIGEST"
}
immutable "$version"
immutable "sha-$GITHUB_SHA"
# Moving aliases are intentionally mutable, after immutable promotion.
docker buildx imagetools create -t "$IMAGE:$series" -t "$IMAGE:latest" "$IMAGE@$DIGEST"
test "$(digest_for "$IMAGE:$series")" = "$DIGEST"
test "$(digest_for "$IMAGE:latest")" = "$DIGEST"
notes="Verified multi-architecture OCI image: `$IMAGE@$DIGEST` (linux/amd64, linux/arm64). Pin the digest in production. See docs/release.md for verification and upgrade/rollback instructions."
gh release create "$TAG" --target "$GITHUB_SHA" --title "$TAG" --generate-notes --notes "$notes" \
    release/release.json release/sbom-amd64.spdx.json release/sbom-arm64.spdx.json release/SHA256SUMS
