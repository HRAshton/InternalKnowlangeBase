# Contributing

Use a branch and conventional commits, open a PR, and keep the changes focused. See the PR template and AGENTS.md. Test using synthetic data only. Never include actual corporate knowledge, credentials, or production snapshots.

Run python -m unittest discover -s tests -v, python scripts/check_upgrade.py (full Git history), and the Docker integration checks described in docs/acceptance.md. The CI tool pins are in requirements-ci.txt. Run ruff check --select E9,F63,F7,F82 gateway tests scripts. Formatting and type checking are initially informational baselines; do not reformat unrelated code.

The Monday dependency batch is squash-merged only after required CI passes. See docs/release.md for the Thursday release and owner-controlled settings.
