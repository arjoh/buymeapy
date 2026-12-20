"""Release guard and retry checks without live publication."""

import importlib.util
import pathlib

import pytest

MODULE_PATH = pathlib.Path(__file__).parents[1] / ".github/release_tools.py"
SPEC = importlib.util.spec_from_file_location("release_tools", MODULE_PATH)
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)


def test_release_owner_and_approved_source():
    pr = {
        "merged": True,
        "merge_commit_sha": "merge",
        "merged_by": {"login": "arjoh"},
        "base": {"ref": "main"},
        "head": {
            "ref": "develop",
            "sha": "approved",
            "repo": {"full_name": "arjoh/buymeapy"},
        },
    }
    assert release.authorized(pr, "arjoh/buymeapy", "merge", "approved")
    assert not release.authorized(
        pr, "arjoh/buymeapy", "different", "approved"
    )
    assert not release.authorized(pr, "arjoh/buymeapy", "merge", "different")
    pr["merged_by"]["login"] = "other"
    assert not release.authorized(pr, "arjoh/buymeapy", "merge", "approved")
    pr["merged_by"]["login"] = "arjoh"
    pr["head"]["repo"]["full_name"] = "fork/buymeapy"
    assert not release.authorized(pr, "arjoh/buymeapy", "merge", "approved")


def test_partial_publication_resume_and_conflict():
    local = {"wheel": "sha1", "sdist": "sha2"}
    assert release.missing(local, {}) == {"wheel", "sdist"}
    assert release.missing(local, {"wheel": "sha1"}) == {"sdist"}
    assert not release.missing(local, local)
    with pytest.raises(ValueError, match="differs"):
        release.missing(local, {"wheel": "different"})
    with pytest.raises(ValueError, match="Unexpected"):
        release.missing(local, {"other": "sha"})


def test_changelog_groups_development_prs(monkeypatch, tmp_path):

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_REPOSITORY", "arjoh/buymeapy")
    (tmp_path / ".github").mkdir()
    (tmp_path / "bundle").mkdir()
    config_path = MODULE_PATH.with_name("release.yml")
    (tmp_path / ".github/release.yml").write_text(config_path.read_text())

    def pr(number, base, title, labels):
        return {
            "number": number,
            "base": {"ref": base},
            "title": title,
            "merged_at": "2026-12-20",
            "labels": [{"name": label} for label in labels],
        }

    monkeypatch.setattr(release, "git", lambda *args: "a\nb")
    monkeypatch.setattr(
        release,
        "gh",
        lambda *args: [
            pr(1, "develop", "New feature", ["enhancement"]),
            pr(2, "develop", "Correct bug", ["bug"]),
            pr(3, "main", "Release PR", ["release"]),
            pr(4, "develop", "Housekeeping", []),
        ],
    )
    release.notes("before", "after", "v0.1.5")
    notes = (tmp_path / "bundle/release-notes.md").read_text()
    assert notes.count("New feature") == 1
    assert "## Features" in notes and "## Fixes" in notes
    assert "## Maintenance" in notes and "Housekeeping" in notes
    assert "Release PR" not in notes
    assert "before...v0.1.5" in notes
