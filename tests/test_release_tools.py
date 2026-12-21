"""Release guard and retry checks without live publication."""

import pathlib
import sys
from unittest.mock import Mock

import pytest

WORKFLOW_PATH = pathlib.Path(__file__).parents[1] / ".github"
sys.path.insert(0, str(WORKFLOW_PATH))
try:
    import git_version
    import release_request
    import release_tools as release
finally:
    sys.path.remove(str(WORKFLOW_PATH))


def test_release_owner_and_approved_source():
    pr = {
        "merged": True,
        "merge_commit_sha": "merge",
        "merged_by": {"login": "arjoh", "id": 2103172},
        "base": {"ref": "main", "repo": {"full_name": "arjoh/buymeapy"}},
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
    config_path = WORKFLOW_PATH / "release.yml"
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
        "pages",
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


def test_verify_pypi_waits_for_delayed_metadata(monkeypatch):
    local = {"wheel": "sha1", "sdist": "sha2"}
    responses = iter([{}] * 25 + [local])
    waits = []
    monkeypatch.setattr(release, "hashes", lambda _: local)
    monkeypatch.setattr(release, "remote_pypi", lambda *_: next(responses))
    monkeypatch.setattr(release.time, "sleep", waits.append)

    release.verify_pypi("0.1.6", False)

    assert waits == [15] * 25


def test_verify_pypi_stops_after_retry_budget(monkeypatch):
    waits = []
    monkeypatch.setattr(release, "hashes", lambda _: {"wheel": "sha1"})
    monkeypatch.setattr(release, "remote_pypi", lambda *_: {})
    monkeypatch.setattr(release.time, "sleep", waits.append)

    with pytest.raises(ValueError, match="Publication incomplete"):
        release.verify_pypi("0.1.6", False)

    assert waits == [15] * 40


def test_verify_pypi_fails_immediately_on_digest_conflict(monkeypatch):
    waits = []
    monkeypatch.setattr(release, "hashes", lambda _: {"wheel": "sha1"})
    monkeypatch.setattr(
        release, "remote_pypi", lambda *_: {"wheel": "different"}
    )
    monkeypatch.setattr(release.time, "sleep", waits.append)

    with pytest.raises(ValueError, match="differs"):
        release.verify_pypi("0.1.6", False)

    assert not waits


def test_versions_use_main_tags_and_the_reviewed_develop_parent(
    monkeypatch, tmp_path
):
    """The released main merge is not in develop's ancestry."""
    monkeypatch.chdir(tmp_path)

    def commit(message):
        git_version.git("commit", "--allow-empty", "-qm", message)
        return git_version.git("rev-parse", "HEAD")

    git = git_version.git
    git("init", "--quiet", "-b", "main")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    commit("initial")
    git("switch", "-q", "-c", "develop")
    approved = commit("develop before first release")
    git("switch", "-q", "main")
    git("merge", "--no-ff", "-qm", "approved release", "develop")
    stable = git("rev-parse", "HEAD")
    git("tag", "v0.1.8")
    assert git_version.build_version() == "0.1.8"
    assert git_version.develop_parent(stable) == approved
    git("switch", "-q", "develop")
    assert git_version.build_version() == "0.2.0b0"
    commit("squashed feature")
    commit("rebased feature")
    assert git_version.build_version() == "0.2.0b2"
    assert git_version.build_version(rehearsal="981") == "0.2.0.dev981"
    git("switch", "-q", "-c", "feature")
    feature = commit("new feature")
    git("tag", "v8.0.0")  # A non-main tag has no effect on a build.
    assert git_version.build_version() == f"0.2.0b3+g{feature}"
    git("switch", "-q", "main")
    git("merge", "--no-ff", "-qm", "candidate merge", "develop")
    assert git_version.build_version() == "0.1.9rc1"
    git("tag", "v0.1.9")
    assert git_version.build_version() == "0.1.9"


@pytest.fixture
def creation(monkeypatch):
    sha = "a" * 40
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("GITHUB_ACTOR_ID", "2103172")
    monkeypatch.setenv("GITHUB_TRIGGERING_ACTOR", "arjoh")
    monkeypatch.setattr(release, "git", lambda *_: sha)
    monkeypatch.setattr(release, "live_main", lambda: sha)
    monkeypatch.setattr(
        release, "version_tags", lambda _: [("0.1.8", "before")]
    )
    monkeypatch.setattr(release, "remote_tag", lambda _: None)
    monkeypatch.setattr(release, "remote_pypi", lambda *_: {})
    monkeypatch.setattr(release, "require_green_merge", Mock())
    monkeypatch.setattr(release, "require_finished_release", Mock())
    return sha, {"sender": {"login": "arjoh", "id": 2103172}}


@pytest.mark.parametrize("version", ["0.1.9", "0.2.0", "1.0.0", "4.5.6"])
def test_accept_explicit_versions(creation, version):
    sha, event = creation
    assert release.creation_target(version, sha, event) == f"v{version}"
    release.require_green_merge.assert_called_once_with(sha)
    release.require_finished_release.assert_called_once_with("0.1.8")


@pytest.mark.parametrize("version", ["0.1.8", "0.0.9", "00.2.0", "0.2.0rc1"])
def test_reject_invalid_or_out_of_order_versions(creation, version):
    with pytest.raises(ValueError):
        release.creation_target(version, *creation)
    release.require_green_merge.assert_not_called()


def test_reject_unauthorized_sender(creation):
    sha, event = creation
    event["sender"]["id"] = 42
    with pytest.raises(ValueError, match="Only arjoh"):
        release.creation_target("0.1.9", sha, event)


def test_reject_non_main_and_advanced_main(creation, monkeypatch):
    monkeypatch.setenv("GITHUB_REF", "refs/heads/develop")
    with pytest.raises(ValueError, match="Only arjoh"):
        release.creation_target("0.1.9", *creation)
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setattr(
        release, "live_main", Mock(side_effect=[creation[0], "moved"])
    )
    with pytest.raises(ValueError, match="advanced"):
        release.creation_target("0.1.9", *creation)


def test_reject_existing_tag_and_incomplete_release(creation, monkeypatch):
    monkeypatch.setattr(release, "remote_tag", lambda _: {"sha": "other"})
    with pytest.raises(ValueError, match="already exists"):
        release.creation_target("0.1.9", *creation)
    monkeypatch.setattr(release, "remote_tag", lambda _: None)
    release.require_finished_release.side_effect = ValueError("incomplete")
    with pytest.raises(ValueError, match="incomplete"):
        release.creation_target("0.1.9", *creation)


def test_release_request_dry_run_and_mock_dispatch(monkeypatch, capsys):
    sha = "a" * 40
    monkeypatch.setattr(
        release_request, "remote_versions", lambda: (sha, {"0.1.8": "b" * 40})
    )
    command = Mock()
    monkeypatch.setattr(release_request.subprocess, "run", command)
    assert release_request.request(None, dry_run=True) == 0
    assert "Suggested minor: 0.2.0" in capsys.readouterr().out
    command.assert_not_called()

    monkeypatch.setattr("builtins.input", lambda _: "v1.0.0")
    assert release_request.request("1.0.0", expected_sha=sha) == 0
    command.assert_called_once_with(
        [
            "gh",
            "workflow",
            "run",
            "create-release-tag.yml",
            "--repo",
            "arjoh/buymeapy",
            "--ref",
            "main",
            "-f",
            "version=1.0.0",
            "-f",
            f"expected_sha={sha}",
        ],
        check=True,
    )


def test_tag_publication_requires_app_ref_commit_and_latest_version(
    monkeypatch,
):
    sha = "a" * 40
    ref = "refs/tags/v0.1.9"
    for key, value in {
        "GITHUB_EVENT_NAME": "push",
        "GITHUB_REF": ref,
        "GITHUB_REF_NAME": "v0.1.9",
        "GITHUB_SHA": sha,
        "GITHUB_REF_PROTECTED": "true",
        "RELEASE_APP_BOT_LOGIN": "release-app[bot]",
    }.items():
        monkeypatch.setenv(key, value)
    event = {
        "ref": ref,
        "after": sha,
        "created": True,
        "sender": {"login": "release-app[bot]", "type": "Bot"},
    }
    monkeypatch.setattr(release, "event_payload", lambda: event)
    monkeypatch.setattr(release, "git", lambda *_: sha)
    monkeypatch.setattr(
        release, "remote_tag", lambda _: {"sha": sha, "type": "commit"}
    )
    monkeypatch.setattr(release, "live_main", lambda: sha)
    tags = [("0.1.8", "before"), ("0.1.9", sha)]
    monkeypatch.setattr(release, "version_tags", lambda _: tags)
    monkeypatch.setattr(
        release, "require_green_merge", lambda _: "develop-head"
    )
    monkeypatch.setattr(
        release, "develop_parent", lambda _: "previous-develop"
    )
    monkeypatch.setattr(release, "require_finished_release", Mock())
    output = {}
    monkeypatch.setattr(release, "output", output.__setitem__)

    release.authorize_tag()
    assert output == {
        "tag": "v0.1.9",
        "version": "0.1.9",
        "before": "previous-develop",
        "develop_head": "develop-head",
    }
    tags.append(("0.2.0", "newer"))
    with pytest.raises(ValueError, match="newest"):
        release.authorize_tag()

    event["sender"]["login"] = "other-app[bot]"
    with pytest.raises(ValueError, match="release app"):
        release.authorize_tag()
