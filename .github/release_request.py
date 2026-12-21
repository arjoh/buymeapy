"""Review and request a stable version for the exact remote main commit."""

import argparse
import re
import subprocess

from git_version import SHA, STABLE, git, version_tuple

REPO = "arjoh/buymeapy"
REMOTE = f"https://github.com/{REPO}.git"
TAG = re.compile(r"refs/tags/v(" + STABLE.pattern + r")(?:\^\{\})?")


def remote_versions():
    main = None
    tags = {}
    for line in git(
        "ls-remote", REMOTE, "refs/heads/main", "refs/tags/v*"
    ).splitlines():
        sha, ref = line.split()
        if ref == "refs/heads/main":
            main = sha
        match = TAG.fullmatch(ref)
        if match:
            tags[match[1]] = sha
    if main is None or not SHA.fullmatch(main) or not tags:
        raise ValueError("Could not identify remote main and the stable tags")
    return main, tags


def suggested_versions(latest):
    major, minor, patch = version_tuple(latest)
    return f"{major}.{minor}.{patch + 1}", f"{major}.{minor + 1}.0"


def request(version, expected_sha=None, dry_run=False):
    sha, tags = remote_versions()
    if expected_sha and expected_sha != sha:
        raise ValueError(f"Main no longer matches {expected_sha}")
    latest = max(tags, key=version_tuple)
    patch, minor = suggested_versions(latest)
    print(f"Repository: {REPO}\nRemote main: {sha}\nLatest stable: v{latest}")
    print(f"Suggested patch: {patch}\nSuggested minor: {minor}")
    if not version:
        if dry_run:
            version = patch
        else:
            version = input(f"Stable version [{patch}]: ").strip() or patch
    if version_tuple(version) <= version_tuple(latest) or version in tags:
        raise ValueError(f"v{version} must be newer than v{latest} and unused")
    print(f"Request v{version} for {sha} through Authorize stable version.")
    if sha in tags.values():
        print(
            "Remote main already has a stable tag. A newer merge is required."
        )
        return 0 if dry_run else 1
    if dry_run:
        return 0
    if input(f"Type v{version} to confirm: ").strip() != f"v{version}":
        print("Release request canceled.")
        return 1
    current_sha, current_tags = remote_versions()
    if current_sha != sha or current_tags != tags:
        raise ValueError(
            "Remote main or stable tags changed during confirmation"
        )
    subprocess.run(
        [
            "gh",
            "workflow",
            "run",
            "create-release-tag.yml",
            "--repo",
            REPO,
            "--ref",
            "main",
            "-f",
            f"version={version}",
            "-f",
            f"expected_sha={sha}",
        ],
        check=True,
    )
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version")
    parser.add_argument("--expected-sha")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        raise SystemExit(
            request(args.version, args.expected_sha, args.dry_run)
        )
    except (ValueError, EOFError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")
