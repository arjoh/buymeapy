"""Release authorization, artifact identity and changelog helpers."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import tomllib
import urllib.error
import urllib.request
from pathlib import Path


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def gh(*args):
    return json.loads(subprocess.check_output(["gh", "api", *args], text=True))


def version_at(ref):
    data = git("show", f"{ref}:pyproject.toml")
    return tomllib.loads(data)["project"]["version"]


def version_tuple(version):
    if not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", version):
        raise ValueError(f"Not a stable release version: {version}")
    return tuple(map(int, version.split(".")))


def authorized(pr, repo, commit, develop_head):
    return (
        pr.get("merged") is True
        and pr.get("merge_commit_sha") == commit
        and (pr.get("merged_by") or {}).get("login") == "arjoh"
        and pr["base"]["ref"] == "main"
        and pr["head"]["ref"] == "develop"
        and (pr["head"].get("repo") or {}).get("full_name") == repo
        and pr["head"]["sha"] == develop_head
    )


def output(name, value):
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print(f"{name}={value}", file=out)


def authorize():
    repo = os.environ["GITHUB_REPOSITORY"]
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    sha = os.environ["GITHUB_SHA"]
    if (
        repo != "arjoh/buymeapy"
        or os.environ["GITHUB_REF"] != "refs/heads/main"
        or event.get("forced")
        or event.get("created")
        or event.get("deleted")
        or event.get("after") != sha
    ):
        raise ValueError("Not a main release merge")
    parents = git("show", "-s", "--format=%P", sha).split()
    if len(parents) != 2 or parents[0] != event["before"]:
        raise ValueError("An owner-approved merge commit is required")
    before, develop_head = parents
    release_pr = None
    for attempt in range(6):
        candidates = gh(f"repos/{repo}/commits/{sha}/pulls?per_page=100")
        for candidate in candidates:
            pr = gh(f"repos/{repo}/pulls/{candidate['number']}")
            if authorized(pr, repo, sha, develop_head):
                release_pr = pr
                break
        if release_pr:
            break
        time.sleep(5)
    if not release_pr:
        raise ValueError("No matching owner-approved develop → main PR")
    version = version_at(sha)
    if version != version_at(develop_head):
        raise ValueError("Release changed the development version")
    version_tuple(version)
    previous = ""
    if git("ls-tree", "--name-only", before, "pyproject.toml"):
        old = version_at(before)
        if version_tuple(version) <= version_tuple(old):
            raise ValueError("Release version did not increase")
        previous = f"v{old}"
        if git("rev-parse", f"{previous}^{{commit}}") != before:
            raise ValueError("Previous stable tag does not match main")
    tag = f"v{version}"
    existing = git("tag", "--list", tag)
    if existing and git("rev-parse", f"{tag}^{{commit}}") != sha:
        raise ValueError("Release tag already points to another commit")
    output("version", version)
    output("tag", tag)
    output("previous", previous)
    output("before", before)
    output("develop_head", develop_head)


def notes(before, head, tag):
    repo = os.environ["GITHUB_REPOSITORY"]
    config = json.loads(Path(".github/release.yml").read_text())["changelog"]
    excluded = set(config["exclude"]["labels"])
    categories = config["categories"]
    groups = {c["title"]: [] for c in categories}
    seen = set()
    for commit in git(
        "rev-list", "--reverse", f"{before}..{head}"
    ).splitlines():
        for pr in gh(f"repos/{repo}/commits/{commit}/pulls?per_page=100"):
            number = pr["number"]
            if (
                number in seen
                or pr["base"]["ref"] != "develop"
                or not pr.get("merged_at")
            ):
                continue
            seen.add(number)
            labels = {label["name"] for label in pr["labels"]}
            if excluded & labels:
                continue
            title = " ".join(pr["title"].splitlines())
            for category in categories:
                match = set(category["labels"])
                if "*" in match or labels & match:
                    groups[category["title"]].append(f"- {title} (#{number})")
                    break
    lines = [
        f"# buymeapy {tag}",
        "",
        "## Installation",
        "",
        "```sh",
        "pip install buymeapy",
        'pip install "buymeapy[tui]"',
        "```",
        "",
    ]
    for title, entries in groups.items():
        if entries:
            lines += [f"## {title}", "", *entries, ""]
    lines += [
        f"**Full changelog:** https://github.com/{repo}/compare/{before}...{tag}"
    ]
    Path("bundle/release-notes.md").write_text("\n".join(lines) + "\n")


def hashes(folder):
    paths = sorted(Path(folder).iterdir())
    if len(paths) != 2 or not all(p.is_file() for p in paths):
        raise ValueError("Expected exactly two distributions")
    if (
        len([p for p in paths if p.name.endswith(".whl")]) != 1
        or len([p for p in paths if p.name.endswith(".tar.gz")]) != 1
    ):
        raise ValueError("Expected a wheel and sdist")
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def remote_pypi(domain, version):
    url = f"https://{domain}/pypi/buymeapy/{version}/json"
    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            data = json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return {}
        raise
    return {
        item["filename"]: item["digests"]["sha256"] for item in data["urls"]
    }


def missing(local, remote):
    if set(remote) - set(local):
        raise ValueError("Unexpected files exist for this version")
    for name, digest in remote.items():
        if local[name] != digest:
            raise ValueError(f"Published file differs: {name}")
    return set(local) - set(remote)


def prepare_pypi(version, test):
    domain = "test.pypi.org" if test else "pypi.org"
    local = hashes("bundle/dist")
    pending = missing(local, remote_pypi(domain, version))
    Path("pending").mkdir(exist_ok=True)
    for name in sorted(pending):
        shutil.copyfile(Path("bundle/dist") / name, Path("pending") / name)
    output("publish", "true" if pending else "false")


def verify_pypi(version, test):
    domain = "test.pypi.org" if test else "pypi.org"
    local = hashes("bundle/dist")
    # Different runners may see stale PyPI metadata after publication.
    # Allow ten minutes of retry intervals, but fail immediately on conflicts.
    for attempt in range(41):
        pending = missing(local, remote_pypi(domain, version))
        if not pending:
            print(f"Verified both package SHA-256 digests on {domain}")
            return
        if attempt < 40:
            print(f"Waiting for {domain}: {', '.join(sorted(pending))}")
            time.sleep(15)
    raise ValueError("Publication incomplete")


def manifest():
    files = hashes("bundle/dist")
    Path("bundle/SHA256SUMS").write_text(
        "".join(f"{digest}  {name}\n" for name, digest in files.items())
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command",
        choices=[
            "authorize",
            "notes",
            "manifest",
            "prepare-pypi",
            "verify-pypi",
        ],
    )
    parser.add_argument("--version")
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--before")
    parser.add_argument("--head")
    parser.add_argument("--tag")
    args = parser.parse_args()
    if args.command == "authorize":
        authorize()
    elif args.command == "notes":
        notes(args.before, args.head, args.tag)
    elif args.command == "manifest":
        manifest()
    elif args.command == "prepare-pypi":
        prepare_pypi(args.version, args.test)
    else:
        verify_pypi(args.version, args.test)


if __name__ == "__main__":
    main()
