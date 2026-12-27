#!/usr/bin/env bash
# Download only the official release asset with a pinned, architecture-specific digest.
set -euo pipefail
version=0.77.0
case "$(uname -m)" in
  x86_64)
    platform=64bit
    digest=c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6
    ;;
  aarch64|arm64)
    platform=ARM64
    digest=fd74c0251b136a68532f1cdbe38c3a52c2da1b4f11b0b81f643babfbc36ca595
    ;;
  *)
    echo "Unsupported Trivy runner architecture" >&2
    exit 1
    ;;
esac
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
asset="trivy_${version}_Linux-${platform}.tar.gz"
url="https://github.com/aquasecurity/trivy/releases/download/v${version}/${asset}"
curl --fail --show-error --silent --location --retry 3 --connect-timeout 15 --max-time 240 "$url" -o "$work/$asset"
printf '%s  %s\n' "$digest" "$work/$asset" | sha256sum --check --strict
tar -xzf "$work/$asset" -C "$work" trivy
mkdir -p "$HOME/.local/bin"
install -m 0755 "$work/trivy" "$HOME/.local/bin/trivy"
"$HOME/.local/bin/trivy" --version
printf '%s\n' "$HOME/.local/bin" >> "$GITHUB_PATH"
