import json
import os
import re
import subprocess
import tomllib
from pathlib import Path


def version_at(ref: str) -> tuple[int, int, int]:
    project = subprocess.check_output(
        ["git", "show", f"{ref}:pyproject.toml"], text=True
    )
    version = tomllib.loads(project)["project"]["version"]
    match = re.fullmatch(
        r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", version
    )
    if match is None:
        raise SystemExit("Version must use major.minor.patch.")
    major, minor, patch = match.groups()
    return int(major), int(minor), int(patch)


def check_pull_request(event: dict) -> None:
    pull_request = event["pull_request"]
    base = pull_request["base"]
    head = pull_request["head"]
    merged_version = version_at("HEAD")

    if base["ref"] == "main":
        if (
            head["ref"] != "develop"
            or head["repo"]["id"] != base["repo"]["id"]
        ):
            raise SystemExit(
                "Release PRs must use this repository's develop branch."
            )
        # The initial stable baseline contains no package yet.
        previous_project = subprocess.check_output(
            ["git", "ls-tree", "--name-only", base["sha"], "pyproject.toml"],
            text=True,
        ).strip()
        if previous_project and merged_version <= version_at(base["sha"]):
            raise SystemExit(
                "Release version must be higher than the version on main."
            )
        return

    if base["ref"] != "develop":
        raise SystemExit("Development PRs must target develop.")


if __name__ == "__main__":
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    check_pull_request(event)
