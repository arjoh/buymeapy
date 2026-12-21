"""Create a draft from verified artifacts and publish it only after PyPI."""

import hashlib
import os
import subprocess
import sys
from pathlib import Path

from release_tools import REPO, gh, hashes, missing, remote_tag


def command(*args):
    subprocess.run(["gh", *args], check=True)


def get_release(repo, tag):
    pages = gh(f"repos/{repo}/releases?per_page=100", "--paginate", "--slurp")
    releases = [
        release
        for page in pages
        for release in page
        if release["tag_name"] == tag
    ]
    if len(releases) > 1:
        raise ValueError("Multiple releases for this tag")
    return releases[0] if releases else None


def asset_hash(repo, asset):
    digest = asset.get("digest")
    if digest and digest.startswith("sha256:"):
        return digest.removeprefix("sha256:")
    data = subprocess.check_output(
        [
            "gh",
            "api",
            "-H",
            "Accept: application/octet-stream",
            f"repos/{repo}/releases/assets/{asset['id']}",
        ]
    )
    return hashlib.sha256(data).hexdigest()


def main():
    mode, tag = sys.argv[1:]
    repo, sha = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_SHA"]
    if repo != REPO or os.environ["GITHUB_REF"] != f"refs/tags/{tag}":
        raise ValueError("Not a stable tag release")
    target = remote_tag(tag)
    if not target or target["sha"] != sha or target["type"] != "commit":
        raise ValueError("Release tag does not point to the approved merge")
    local = hashes("bundle/dist")
    release = get_release(repo, tag)
    if release is None and mode == "draft":
        release = gh(
            f"repos/{repo}/releases",
            "-X",
            "POST",
            "-f",
            f"tag_name={tag}",
            "-f",
            f"target_commitish={sha}",
            "-F",
            "draft=true",
            "-f",
            f"name=buymeapy {tag}",
            "-f",
            f"body={Path('bundle/release-notes.md').read_text()}",
        )
    if release is None:
        raise ValueError("Missing draft release")
    remote = {
        asset["name"]: asset_hash(repo, asset) for asset in release["assets"]
    }
    pending = missing(local, remote)
    if pending and not release["draft"]:
        raise ValueError("Published GitHub release is incomplete")
    if mode == "draft":
        for name in sorted(pending):
            command(
                "release",
                "upload",
                tag,
                str(Path("bundle/dist") / name),
                "--repo",
                repo,
            )
        release = get_release(repo, tag)
        remote = {
            asset["name"]: asset_hash(repo, asset)
            for asset in release["assets"]
        }
    if missing(local, remote):
        raise ValueError("GitHub release is incomplete")
    if mode == "publish" and release["draft"]:
        gh(
            f"repos/{repo}/releases/{release['id']}",
            "-X",
            "PATCH",
            "-F",
            "draft=false",
        )
    print("Verified both GitHub release asset SHA-256 digests")


if __name__ == "__main__":
    main()
