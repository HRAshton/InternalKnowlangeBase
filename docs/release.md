# Release policy and supply-chain checks

## Schedule (Europe/Belgrade)

| Day | Activity |
| --- | --- |
| Monday | Renovate may create/update one grouped dependency PR and squash-automerge it once all required checks pass. |
| Tuesday | Weekly OpenSSF Scorecard scan (09:27 UTC). |
| Thursday | Weekly verified release at 04:17 UTC (05:17 CET / 06:17 CEST). |

The Renovate hosted app decides when it runs; the schedule restricts actions to Monday local time, not a guarantee of an exact minute. All enabled routine update types, including major/minor/patch, pins, digests and GitHub Actions, are grouped into one PR with a one-PR concurrency limit. Python packages have a three-day minimum release age where timestamps exist. The Python base stays on the supported 3.12-slim series and digest updates remain automatic. Dependency conflicts or failing checks block the entire batch. If Monday's checks do not turn green before the window closes, automerge waits until the next Monday. Automatic security-alert PRs are disabled in Renovate to preserve the one-batch schedule; keep GitHub vulnerability alerts enabled and handle urgent fixes through a reviewed emergency PR and manual release. No branch automerge and no native platform auto-merge shortcut.

## Release behavior

The scheduled workflow runs only from main. A manual dispatch on main is available for an authorized emergency release. It enumerates published stable GitHub releases, confirms the highest stable tag is an ancestor of the selected main commit, compares Git trees, and skips unchanged trees (including reverted changes). First release: v0.3.0. Thereafter conventional breaking changes increment major, feat increments minor, and all other changed trees increment patch. Prereleases and drafts do not count as published stable releases. Existing conflicting Git or image tags fail closed rather than being overwritten.

The release workflow calls the same required CI as PRs against its immutable event SHA. Both linux/amd64 and linux/arm64 run on native GitHub runners, exercise live MCP, HTTP inspection, authentication, rotation, persistence, registry Compose and the research pack. Chromium and Firefox browser UI checks run on amd64. Existing historical PR #1 database migration, snapshot and concurrency tests remain required. Each native build uses the pinned base digest and exact Python version lock. The release job loads the same checksummed Docker archives tested and scanned by CI; it does not rebuild. It verifies image IDs, architecture, OCI revision/version labels, registry config digest and the two-platform index.

The workflow generates a per-platform SPDX JSON SBOM with Syft, scans the actual images with Trivy, publishes GitHub artifact attestations for index provenance and each platform SBOM, and signs the index using keyless Cosign and GitHub OIDC. It verifies the signature and GitHub provenance before promoting release tags. The GitHub release includes both SBOMs, release.json (source SHA, image/index and platform digests) and SHA256SUMS. Image tags are version (e.g. 0.3.0), full source sha-* (immutable by this workflow), major.minor and latest (moving). Candidate tags are temporary references to tested artifacts, not stable versions. No production data, runtime secrets, deployment credentials or host snapshots are included.

If there is no published stable release, the first Thursday run with green checks will publish v0.3.0. PR checks never write to GHCR or create release tags. GitHub's repository and package visibility settings govern public availability. There is no automatic production deployment.

## Quality gates

- Python compile and Ruff correctness rules E9/F63/F7/F82, unit tests and historical migration regression, synthetic retrieval benchmark.
- Coverage.py branch/line coverage for gateway Python, saved as a CI artifact. Formatting and mypy start as informational baselines, not merge-blocking until debt is resolved. Codecov upload is opt-in on main and informational; no invented coverage threshold or browser coverage claim.
- REUSE lint, Gitleaks secret scanning, Hadolint, actionlint workflow syntax validation, pip-audit of the exact runtime Python version lock, CodeQL Python and JavaScript analysis.
- Trivy full image vulnerability report. All CRITICAL findings and HIGH findings with an available fix block the pipeline; unfixed HIGH and lower severities remain visible in the report. Python dependency audit findings block independently. Missing/malformed scan reports fail closed. No automatic CVE exceptions; review and document any future exception explicitly.
- Native multi-architecture MCP and deployment tests; Chromium and Firefox on amd64. Per-platform SBOM and vulnerability reports uploaded to Actions.
- Aggregate required job succeeds only if offline, both integration jobs, source-security and CodeQL jobs all succeed. CodeQL uploads findings; enforce a separate code scanning severity rule if desired (successful analysis is not absence of findings).

The runtime requirements.txt pins Linux/Python 3.12 runtime versions, starting from green main CI run 52109007793 and updating FastMCP and fastmcp-slim to 3.4.10 for PYSEC-2026-2475, PYSEC-2026-2476 and GHSA-7xgj-8392-5q4r, and docutils to 0.23.1 for GHSA-c3cf-rq9c-2hg9 and GHSA-v94f-35v7-v735, using the upstream dependency metadata. Docker installs with --no-deps and runs pip check; update compatible pins together. These are exact version pins, not per-wheel hashes; do not claim independently bit-identical builds. CI tool top-level versions and base OCI digest are pinned. Trivy is installed from the official v0.77.0 release archive, with pinned per-architecture SHA-256 digests in scripts/install_trivy.sh; update the version and both hashes together. External scanners and their advisory databases may change; their results are time-dependent. Release artifacts and signatures identify what was actually shipped. No claim of a particular SLSA level, ISO certification or vulnerability-free code.

## Verify and deploy

Read the immutable index digest and source SHA in the published release.json. Use current, approved Cosign and gh tools:

```bash
IMAGE=ghcr.io/hrashton/internalknowlangebase
DIGEST=sha256:REPLACE_WITH_APPROVED_INDEX_DIGEST
cosign verify --certificate-identity https://github.com/HRAshton/InternalKnowlangeBase/.github/workflows/release.yml@refs/heads/main --certificate-oidc-issuer https://token.actions.githubusercontent.com "$IMAGE@$DIGEST"
gh attestation verify "oci://$IMAGE@$DIGEST" --repo HRAshton/InternalKnowlangeBase
# Optional: verify each platform SBOM against the platform digest from release.json.
gh attestation verify "oci://$IMAGE@REPLACE_WITH_PLATFORM_DIGEST" --repo HRAshton/InternalKnowlangeBase --predicate-type https://spdx.dev/Document
sha256sum -c SHA256SUMS
```

Pin the verified digest in Dokploy's runtime KB_IMAGE; set compose path to compose.registry.yaml. Keep the existing Compose project name, volume mount at /data, runtime KB_TOKEN, pack and DB path. Stop the previous service if changing deployment type to avoid competing writers or duplicate instances. See upgrade.md and deployment.md. Take an independent backup before upgrading even though startup migrations make automatic snapshots. Do not run down --volumes on production. The local source-build configuration remains supported, including the mounted token override with either Compose file. Use the previous verified image digest and the documented database backup/restore procedure for rollback; no automatic deployment or rollback is performed by release CI.

If publication is interrupted after pushing a version or SHA tag but before creating the GitHub release, the next attempt may refuse to overwrite a conflicting immutable tag. Inspect the candidate digest, its source label, attestations and signatures, and existing Git tags. An authorized maintainer must reconcile the partial publication (complete the matching release if verified, or choose a new version through an explicit reviewed change). Do not silently repoint an immutable tag. Candidate tags can be cleaned manually under an approved registry retention policy; keep released digests, SBOMs and attestations. Registry package deletion can break verification and rollback.

## Repository owner activation checklist

These settings are not enforced merely by committed files:

1. Install the Renovate GitHub App for this repository. Enable squash merge. Configure a main branch ruleset requiring pull requests, branches up to date, and the **required** job of Context engine CI. Enforce CodeQL findings through code scanning rules where available. Ensure Renovate can merge its own grouped PRs after the required status; approval rules must allow the intended bot workflow without bypassing the required checks. No automation may bypass failed CI. Enable Dependabot vulnerability alerts for emergency triage.
2. Register this repository at https://api.reuse.software/ and complete the email confirmation. Local REUSE lint is already required. The hosted badge may initially be unknown.
3. Run Weekly OpenSSF Scorecard on main to publish the initial public assessment; automatic weekly scan runs thereafter. OpenSSF Best Practices Badge is a separate self-assessment at https://www.bestpractices.dev/ requiring maintainer registration and truthful answers; Scorecard is not a certification. Do not display a Best Practices badge until actually earned.
4. Connect the repository at https://codecov.io/ and enable the repository variable CODECOV_ENABLED=true if OIDC uploads are configured. Until then coverage is available from Actions artifacts and the hosted badge may be unavailable. Establish a baseline before enforcing thresholds.
5. Ensure public-repository code scanning and artifact attestations are enabled, Actions can use standard public arm64 runners, and the workflow can publish packages/releases with its scoped GITHUB_TOKEN. After the first release, verify GHCR package visibility and linked repository permissions; if the desired image is public, an authorized owner may need to change package visibility. Do not make production data public. Restrict tag/release writes to authorized maintainers/workflow. Scheduled workflows run from the default branch and may be delayed by GitHub or disabled for inactive public repositories.
6. Verify green required CI and first release workflow, GHCR pull from an approved production network, signature verification, backup and canary upgrade. Do not enable production automatic deployment from latest.

No third-party account registration, security attestation, published image, or branch protection is asserted until its actual status is verified.
