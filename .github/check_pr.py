"""Validate the release PR source and exercise the Git version policy."""

import json
import os
from pathlib import Path

from git_version import build_version


def check_pull_request(event):
    pr = event["pull_request"]
    base, head = pr["base"], pr["head"]
    if base["ref"] == "main":
        if (
            head["ref"] != "develop"
            or (head.get("repo") or {}).get("id") != base["repo"]["id"]
        ):
            raise SystemExit(
                "Release PRs must use this repository's develop branch."
            )
        version = build_version("main")
        if "rc" not in version:
            raise SystemExit("Expected an untagged release candidate.")
    elif base["ref"] == "develop":
        version = build_version("feature")
        if "b" not in version or "+g" not in version:
            raise SystemExit("Expected a development version.")
    else:
        raise SystemExit("Development PRs must target develop.")
    print(f"Git-derived version: {version}")


if __name__ == "__main__":
    check_pull_request(
        json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    )
