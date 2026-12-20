# Contributing

## Development

- Start from `develop` and open a PR into `develop`.
- Do not bump the patch version in ordinary development PRs. CI only requires a valid version on `develop`. After merging, the version workflow commits a Poetry patch bump directly to `develop` if the merge did not increase the version. An explicitly higher major, minor or patch version is preserved. No separate version PR is created.
- Use Python 3.14 for local development and run the formatting, lint, test, and build checks before asking for review. Keep package code compatible with Python 3.12 (including the Black target). Development CI runs on Python 3.12; release CI also tests 3.13 and 3.14.

Set up the local development environment and run the tests:

```sh
poetry env use 3.14
poetry sync --extras tui
poetry run pre-commit install
poetry run pytest
```

To manually check the built distributions when needed:

```sh
poetry build
poetry run twine check --strict dist/*
```

## Stable releases

- `develop` is the default branch. The stable branch `main` starts at the shared initial commit. That baseline precedes the first release.
- A release PR goes from this repository's `develop` into `main`. Repository owner `arjoh` authorizes the release by reviewing the exact changes and green CI, then merging with **Create a merge commit**. The merged version must be strictly higher than the version already on `main`; any major, minor or patch increase is accepted. No additional release-specific bump is required.
- Keep release PRs owner-controlled. Before merging, review the head commit again if `develop` advanced. Any release tag or package publication belongs to the owner-authorized release workflow.

## GitHub rules

Require PRs, up-to-date `verify` checks and resolved review threads on both branches. Keep the existing protections and empty bypass list on `main`. On `develop`, enforce branch deletion and force-push protections in their own ruleset with an empty bypass list. Give only the dedicated version app an always-allow bypass for the separate `develop` PR and required-check ruleset.

The following settings require repository administration:

1. Add a `main`-only branch ruleset requiring merge commits for PRs. Keep squash and rebase unavailable on `main`.
2. Restrict updates to `main` in a separate `main`-only ruleset. Where supported, grant PR-only bypass for the update restriction to the repository administrator role after verifying that `arjoh` is its sole holder. Keep the main PR and CI rules in a ruleset with no bypass. If GitHub cannot scope the restriction to the owner, keep release merge access limited to the owner through repository access.
3. Before enabling publication, configure a `v*` tag creation ruleset that admits only the approved release identity. Use a separate tag ruleset to deny updates and deletions so the creation exception cannot bypass immutability.

The required `verify` check validates the release PR source and version. Maintainers should review edits to CI and its policy script as part of normal PR review. The branch and tag settings establish repository permissions. Owner review of the exact PR head establishes release authorization, without requiring the owner to approve their own PR in GitHub.

## Automatic development version bumps

The workflow compares the versions immediately before and after each merge to `develop`, including squash and rebase merges. If the merge already raised the version, the workflow skips the bump. Otherwise it runs `poetry version patch` and commits only `pyproject.toml` directly to `develop`. The app's own pushes are excluded from version bumping.

Repository administrator setup: install the private `buymeapy-development-version` GitHub App only on this repository with Contents read and write permission. Set the Actions variable `VERSION_APP_ID` and secret `VERSION_APP_PRIVATE_KEY`. Do not grant the general GitHub Actions identity or the development agent a bypass. Restrict changes to the version workflow through ordinary reviewed PRs. GitHub rulesets cannot restrict the app bypass to a particular file; keep its private key exclusive to the trusted version job. The app-token push triggers normal post-push CI. The jobs run one at a time. If a merge advances the branch during a bump, the job fetches the latest head and retries with a regular push. Each bump commit records its source merge so reruns cannot apply it twice.

The workflow requires the app and ruleset configuration before it can operate. No exception applies to main or release tags.

## Release automation and rehearsal

Development CI runs linting and unit tests on Python 3.12. The release PR to
`main` additionally tests 3.13 and 3.14. A successful owner-approved merge
commit from this repository's `develop` starts `release.yml`. It validates
the merge commit and PR's merging actor, builds once on Python 3.12,
validates both distributions and functionally tests the installed wheel
(including the TUI using mocks). The same artifacts are used for GitHub
and PyPI; a GitHub Release is drafted before PyPI and published afterwards.
No workflow on develop can publish to production.

Configure repository environments:
- `github-release`: only the branch `main`; environment variable
  `RELEASE_APP_ID` and secret `RELEASE_APP_PRIVATE_KEY`. A separate private
  release GitHub App installed solely on this repository needs Contents
  read/write and bypass on the `v*` **creation-only** ruleset, never
  on branch rules or on the immutable tag ruleset.
- `pypi`: only the branch `main`; Trusted Publisher on pypi.org:
  project `buymeapy`, owner `arjoh`, repo `buymeapy`, workflow
  `release.yml`, environment `pypi`. No permanent PyPI token.
- `testpypi`: only `develop` and `rehearsal/testpypi`; separate Trusted
  Publisher on test.pypi.org, same owner/repo/project, workflow
  `testpypi.yml`, environment `testpypi`.

For the rehearsal, run **TestPyPI rehearsal** against develop or push an
owner-approved test commit to `rehearsal/testpypi` before merging the
preparatory PR. It uses a unique PEP 440 development version with the
Actions run ID and no Git tag or GitHub Release. It tests the wheel before
upload, verifies both TestPyPI SHA-256 digests and installs the TestPyPI
wheel with dependencies exclusively from production PyPI. Test packages
must not be uploaded to production.

Release notes use the categorized labels in `.github/release.yml` and PRs
merged to develop between the previous stable merge and approved develop
head, including squash or rebase commits; release PRs themselves are omitted.
The first release compares to the initial main baseline.

For retries use **Re-run failed jobs** on the same Actions run. The build job
reuses its retained artifact if present; never upload another build over
existing bytes. A partially completed run resumes missing files only after
comparing all already-published digests. A mismatched tag, unexpected artifact
or hash mismatch stops publication; investigate, do not overwrite or delete
the released version. If the artifact has expired and the recreated bytes
differ, recover the original artifact rather than publishing a new build.
