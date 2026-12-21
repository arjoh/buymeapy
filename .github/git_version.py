"""Resolve build versions from the stable main tags and the commit graph."""

import argparse
import os
import re
import subprocess

STABLE = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
SHA = re.compile(r"[0-9a-f]{40}")


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def version_tuple(version):
    if not STABLE.fullmatch(version):
        raise ValueError(f"Not a canonical stable version: {version}")
    return tuple(map(int, version.split(".")))


def main_ref():
    for ref in ("refs/remotes/origin/main", "refs/heads/main"):
        if git("for-each-ref", "--format=%(refname)", ref) == ref:
            return ref
    raise ValueError("Fetch main and its tags before calculating a version")


def version_tags(ref):
    """Return canonical tags on main in chronological first-parent order."""
    if git("rev-parse", "--is-shallow-repository") == "true":
        raise ValueError("A full Git checkout with tags is required")
    position = {
        sha: index
        for index, sha in enumerate(
            git("rev-list", "--first-parent", "--reverse", ref).splitlines()
        )
    }
    tags = []
    for tag in git("tag", "--list", "v*").splitlines():
        if STABLE.fullmatch(tag[1:]):
            sha = git("rev-parse", f"refs/tags/{tag}^{{commit}}")
            if sha in position:
                tags.append((tag[1:], sha))
    tags.sort(key=lambda tag: position[tag[1]])
    for (old, old_sha), (new, new_sha) in zip(tags, tags[1:]):
        if version_tuple(old) >= version_tuple(new) or old_sha == new_sha:
            raise ValueError(
                "Main has conflicting or out-of-order stable tags"
            )
    return tags


def develop_parent(merge):
    parents = git("show", "-s", "--format=%P", merge).split()
    if len(parents) != 2:
        raise ValueError("Expected a release merge with two parents")
    return parents[1]


def build_version(track=None, rehearsal=None):
    main = main_ref()
    tags = version_tags(main)
    if not tags:
        raise ValueError("No stable release tag found on main")
    sha = git("rev-parse", "HEAD")
    exact = next(
        (version for version, tag_sha in tags if sha == tag_sha), None
    )
    if exact and not rehearsal:
        return exact

    latest, stable_sha = tags[-1]
    major, minor, patch = version_tuple(latest)
    if rehearsal is not None:
        if not re.fullmatch(r"[1-9][0-9]*", rehearsal):
            raise ValueError("Expected a positive Actions run ID")
        return f"{major}.{minor + 1}.0.dev{rehearsal}"

    branch = git("branch", "--show-current")
    if track == "main" or (
        track is None and (branch == "main" or sha == git("rev-parse", main))
    ):
        distance = git(
            "rev-list", "--first-parent", "--count", f"{stable_sha}..{sha}"
        )
        return f"{major}.{minor}.{patch + 1}rc{max(1, int(distance))}"

    anchor = develop_parent(stable_sha)
    distance = git("rev-list", "--first-parent", "--count", f"{anchor}..{sha}")
    version = f"{major}.{minor + 1}.0b{distance}"
    on_develop = track == "develop" or (
        track is None
        and (
            branch == "develop"
            or sha
            in git(
                "for-each-ref",
                "--format=%(objectname)",
                "refs/remotes/origin/develop",
                "refs/heads/develop",
            ).splitlines()
        )
    )
    return version if on_develop else f"{version}+g{sha}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--track", choices=["main", "develop", "feature"])
    parser.add_argument(
        "--rehearsal", default=os.environ.get("BUYMEAPY_TEST_RUN")
    )
    args = parser.parse_args()
    print(build_version(args.track, args.rehearsal))
