"""Plan a stable release of exactly the checked-out main tree, without side effects."""
import argparse
import re
import subprocess
from pathlib import Path

VERSION = re.compile(r"^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
INITIAL = "v0.3.0"


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, text=True).strip()


def version_tuple(tag):
    match = VERSION.fullmatch(tag)
    return tuple(map(int, match.groups())) if match else None


def next_tag(previous, messages):
    major, minor, patch = version_tuple(previous)
    if any(re.search(r"^[a-z]+(?:\([^\n)]*\))?!:", m) or
           re.search(r"(?m)^BREAKING[ -]CHANGE:", m) for m in messages):
        return f"v{major + 1}.0.0"
    if any(re.match(r"^feat(?:\([^\n)]*\))?:", m) for m in messages):
        return f"v{major}.{minor + 1}.0"
    return f"v{major}.{minor}.{patch + 1}"


def plan(root, published):
    stable = [tag for tag in published if version_tuple(tag) is not None]
    previous = max(stable, key=version_tuple) if stable else ""
    target = git(root, "rev-parse", "HEAD")
    if previous:
        prior = git(root, "rev-parse", f"refs/tags/{previous}^{{commit}}")
        if subprocess.run(["git", "merge-base", "--is-ancestor", prior, target],
                          cwd=root, check=False).returncode != 0:
            raise RuntimeError("Latest published stable release is not an ancestor of main")
        if git(root, "rev-parse", f"{prior}^{{tree}}") == git(root, "rev-parse", "HEAD^{tree}"):
            return dict(publish="false", tag="", previous=previous, target=target)
        messages = [m.strip() for m in git(root, "log", "--format=%B%x00", f"{prior}..{target}").split("\0")]
        tag = next_tag(previous, messages)
    else:
        tag = INITIAL
    # Never overwrite a release tag left behind by an interrupted or external publish.
    if git(root, "tag", "--list", tag):
        raise RuntimeError(f"Proposed tag {tag} already exists without a matching published release; reconcile manually")
    return dict(publish="true", tag=tag, previous=previous, target=target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--published-tags", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    result = plan(args.root, args.published_tags.read_text().splitlines())
    with args.output.open("a") as out:
        for key, value in result.items():
            print(f"{key}={value}", file=out)
    print("Release planned: " + result["tag"] if result["publish"] == "true" else "No tree changes; no release.")


if __name__ == "__main__":
    main()
