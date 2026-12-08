import json
import os
import re
import subprocess
import tomllib
from pathlib import Path


def version_at(ref: str) -> str:
    project = subprocess.check_output(
        ["git", "show", f"{ref}:pyproject.toml"], text=True
    )
    return tomllib.loads(project)["project"]["version"]


def check_pull_request(event: dict) -> None:
    pull_request = event["pull_request"]
    base = pull_request["base"]
    head = pull_request["head"]

    if base["ref"] == "main":
        if (
            head["ref"] != "develop"
            or head["repo"]["id"] != base["repo"]["id"]
        ):
            raise SystemExit(
                "Release PRs must use this repository's develop branch."
            )
        if version_at("HEAD") != version_at(head["sha"]):
            raise SystemExit(
                "A release merge must preserve the develop version."
            )
        return

    if base["ref"] != "develop":
        raise SystemExit("Development PRs must target develop.")
    base_version = version_at(base["sha"])
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", base_version)
    if match is None:
        raise SystemExit("The develop version must use major.minor.patch.")
    major, minor, patch = match.groups()
    expected = f"{major}.{minor}.{int(patch) + 1}"
    if version_at(head["sha"]) != expected or version_at("HEAD") != expected:
        raise SystemExit(
            f"Development PRs must bump the version to {expected}."
        )


if __name__ == "__main__":
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    check_pull_request(event)
