"""Release authorization, artifact identity and changelog helpers."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from git_version import SHA, develop_parent, git, version_tags, version_tuple

REPO = "arjoh/buymeapy"
OWNER = "arjoh"
OWNER_ID = 2103172
MAIN = "refs/heads/main"


def gh(*args):
    return json.loads(subprocess.check_output(["gh", "api", *args], text=True))


def pages(endpoint):
    return [
        item for page in gh(endpoint, "--paginate", "--slurp") for item in page
    ]


def authorized(pr, repo, commit, develop_head):
    return (
        pr.get("merged") is True
        and pr.get("merge_commit_sha") == commit
        and (pr.get("merged_by") or {}).get("login") == OWNER
        and (pr.get("merged_by") or {}).get("id") == OWNER_ID
        and pr["base"]["ref"] == "main"
        and (pr["base"].get("repo") or {}).get("full_name") == repo
        and pr["head"]["ref"] == "develop"
        and (pr["head"].get("repo") or {}).get("full_name") == repo
        and pr["head"]["sha"] == develop_head
    )


def output(name, value):
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print(f"{name}={value}", file=out)


def live_main():
    return gh(f"repos/{REPO}/git/ref/heads/main")["object"]["sha"]


def require_green_merge(sha):
    head = develop_parent(sha)
    candidates = pages(f"repos/{REPO}/commits/{sha}/pulls?per_page=100")
    if not any(
        authorized(gh(f"repos/{REPO}/pulls/{pr['number']}"), REPO, sha, head)
        for pr in candidates
    ):
        raise ValueError("No matching owner-approved develop → main PR")
    runs = gh(
        f"repos/{REPO}/actions/workflows/ci.yml/runs"
        f"?event=push&branch=main&head_sha={sha}&per_page=100"
    )["workflow_runs"]
    if not runs:
        raise ValueError("No main CI run found for the approved merge")
    run = max(runs, key=lambda run: run["run_number"])
    if run["head_sha"] != sha or run["conclusion"] != "success":
        raise ValueError("Main CI must pass on the approved merge")
    jobs = gh(f"repos/{REPO}/actions/runs/{run['id']}/jobs?per_page=100")[
        "jobs"
    ]
    if not any(
        job["name"] == "verify" and job["conclusion"] == "success"
        for job in jobs
    ):
        raise ValueError("Required verify job did not pass")
    return head


def require_finished_release(version):
    tag = f"v{version}"
    release = gh(f"repos/{REPO}/releases/tags/{tag}")
    local = {}
    for asset in release["assets"]:
        digest = asset.get("digest") or ""
        if not digest.startswith("sha256:"):
            raise ValueError(f"{tag} has an asset without a SHA-256 digest")
        local[asset["name"]] = digest.removeprefix("sha256:")
    if (
        release["draft"]
        or release["prerelease"]
        or release["tag_name"] != tag
        or set(local) != dist_names(version)
        or remote_pypi("pypi.org", version) != local
    ):
        raise ValueError(f"Previous stable release {tag} is incomplete")


def remote_tag(tag):
    return next(
        (
            ref["object"]
            for ref in gh(f"repos/{REPO}/git/matching-refs/tags/{tag}")
            if ref["ref"] == f"refs/tags/{tag}"
        ),
        None,
    )


def event_payload():
    if os.environ["GITHUB_REPOSITORY"] != REPO:
        raise ValueError("Unexpected repository")
    return json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())


def creation_target(version, expected_sha, event):
    tag = f"v{version}"
    desired = version_tuple(version)
    sender = event.get("sender") or {}
    if (
        os.environ["GITHUB_EVENT_NAME"] != "workflow_dispatch"
        or os.environ["GITHUB_REF"] != MAIN
        or os.environ["GITHUB_ACTOR_ID"] != str(OWNER_ID)
        or os.environ["GITHUB_TRIGGERING_ACTOR"] != OWNER
        or sender.get("login") != OWNER
        or sender.get("id") != OWNER_ID
    ):
        raise ValueError("Only arjoh may dispatch a release on main")
    if (
        not SHA.fullmatch(expected_sha)
        or git("rev-parse", "HEAD") != expected_sha
        or live_main() != expected_sha
    ):
        raise ValueError(
            "The reviewed main SHA is required and must still be current"
        )
    tags = version_tags(expected_sha)
    if not tags:
        raise ValueError("The previous stable release is required")
    previous, previous_sha = tags[-1]
    if expected_sha == previous_sha or desired <= version_tuple(previous):
        raise ValueError("Require a newer version and an untagged main merge")
    if remote_tag(tag):
        raise ValueError(f"Tag {tag} already exists")
    require_green_merge(expected_sha)
    require_finished_release(previous)
    if remote_pypi("pypi.org", version):
        raise ValueError(f"{version} already exists on PyPI")
    # This is the last check before the non-forced push of the exact selected SHA.
    if live_main() != expected_sha:
        raise ValueError("Main advanced during tag validation")
    return tag


def authorize_tag():
    event = event_payload()
    tag = os.environ["GITHUB_REF_NAME"]
    ref = f"refs/tags/{tag}"
    sha = os.environ["GITHUB_SHA"]
    sender = event.get("sender") or {}
    release_bot = os.environ.get("RELEASE_APP_BOT_LOGIN")
    if (
        os.environ["GITHUB_EVENT_NAME"] != "push"
        or os.environ["GITHUB_REF"] != ref
        or os.environ.get("GITHUB_REF_PROTECTED") != "true"
        or not release_bot
        or sender.get("login") != release_bot
        or sender.get("type") != "Bot"
        or event.get("ref") != ref
        or event.get("after") != sha
        or not event.get("created")
        or event.get("forced")
        or event.get("deleted")
    ):
        raise ValueError("Expected a protected tag push by the release app")
    version = tag.removeprefix("v")
    version_tuple(version)
    obj = remote_tag(tag) if tag == f"v{version}" else None
    if not obj or obj["sha"] != sha or obj["type"] != "commit":
        raise ValueError("Tag does not point to the approved merge")
    if git("rev-parse", "HEAD") != sha:
        raise ValueError("Checked out commit does not match the tag")
    tags = version_tags(live_main())
    if len(tags) < 2 or tags[-1] != (version, sha):
        raise ValueError("Tag must be the newest stable release on main")
    previous, previous_sha = tags[-2]
    head = require_green_merge(sha)
    require_finished_release(previous)
    output("version", version)
    output("tag", tag)
    output("before", develop_parent(previous_sha))
    output("develop_head", head)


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
        for pr in pages(f"repos/{repo}/commits/{commit}/pulls?per_page=100"):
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


def dist_names(version):
    return {
        f"buymeapy-{version}-py3-none-any.whl",
        f"buymeapy-{version}.tar.gz",
    }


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


def manifest(version):
    files = hashes("bundle/dist")
    if set(files) != dist_names(version):
        raise ValueError(
            "Distribution filenames do not match the authorized version"
        )
    Path("bundle/SHA256SUMS").write_text(
        "".join(f"{digest}  {name}\n" for name, digest in files.items())
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command",
        choices=[
            "authorize-tag",
            "authorize-creation",
            "notes",
            "manifest",
            "prepare-pypi",
            "verify-pypi",
        ],
    )
    parser.add_argument("--version")
    parser.add_argument("--expected-sha")
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--before")
    parser.add_argument("--head")
    parser.add_argument("--tag")
    args = parser.parse_args()
    if args.command == "authorize-tag":
        authorize_tag()
    elif args.command == "authorize-creation":
        tag = creation_target(args.version, args.expected_sha, event_payload())
        output("tag", tag)
    elif args.command == "notes":
        notes(args.before, args.head, args.tag)
    elif args.command == "manifest":
        manifest(args.version)
    elif args.command == "prepare-pypi":
        prepare_pypi(args.version, args.test)
    else:
        verify_pypi(args.version, args.test)


if __name__ == "__main__":
    main()
