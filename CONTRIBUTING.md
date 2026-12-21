# Contributing

## Development

Start on `develop` and open a PR against `develop`. Fetch full history and tags, including `origin/main`. Use Python 3.14 locally and keep the code compatible with Python 3.12. Development CI verifies Python 3.12. Release PRs and commits on `main` also verify Python 3.13 and 3.14.

```sh
git fetch origin --tags
poetry env use 3.14
poetry sync --extras tui
poetry run pre-commit install
poetry run pytest
poetry check --lock
poetry build
poetry run twine check --strict dist/*
```

Poetry installs the pinned project versioning plugin. Stable versions come from canonical `vMAJOR.MINOR.PATCH` tags on the first-parent history of `main`. On the tagged commit, distributions use the exact stable version. An untagged `main` build proposes the next patch with an `rcN` suffix, where `N` is the number of mainline commits since the stable tag. On `develop`, a build after `v0.1.8` uses `0.2.0bN`. Here `N` counts first-parent commits outside the history of the tagged merge's reviewed develop parent, including squash or rebase commits. A feature build also carries its commit SHA as a PEP 440 local version. Neither the beta nor the candidate determines the owner’s next stable version. After the same commit is released, builds from that tag use the released version.

## Stable releases

1. Open a release PR from this repository's `develop` to `main`. Verify the exact reviewed head and required green checks. Only `arjoh` merges it, using **Create a merge commit**. Wait for the required `verify` job on the new `main` commit.
2. Choose a strictly newer stable version. Use a patch for compatible fixes and a minor for compatible features, including while the project is pre-1.0. Choose a major version for incompatible changes to the supported interface.
3. From an owner-controlled terminal, run `scripts/create-release-tag.sh`. The script reads remote refs, suggests a patch and minor, displays the version and exact target SHA, and requires confirmation. Use `--dry-run` to inspect the proposed action without dispatching. In the GitHub UI, run **Authorize stable version** from `main` and supply the version without `v` and the full reviewed main SHA.
4. As `arjoh`, check the version and SHA again on the workflow run and approve the `release-tag` environment. The workflow revalidates the merge, CI, previous release and live main SHA. The dedicated release app pushes the immutable tag at the chosen SHA. Merging alone never creates a stable tag or publishes.
5. The tag starts **Stable release**. It verifies the tag, source approvals and CI, builds once, checks distributions with Twine and tests the installed wheel outside the checkout. The workflow retains one wheel and sdist and uses their SHA-256 digests throughout. It drafts the GitHub Release, publishes on PyPI via Trusted Publishing and then publishes the GitHub Release. Release notes span the develop commits since the previous published stable tag, even if several main merges occurred between releases.

For retries use **Re-run failed jobs** on the same Actions run. A partially completed run resumes only missing files after comparing existing digests. PyPI metadata verification retries for up to ten minutes. If an artifact expired and rebuilt bytes differ, recover the original artifact before retrying.

## Repository administrator setup

Keep both branches' required PRs and up-to-date `verify` checks, review thread requirements, and protections against deletion and force pushes. Keep `main` merge-commit-only and its separate owner-only update rule. Preserve the two active tag rulesets: only the dedicated release app bypasses creation for `v*`, and nobody can bypass updates and deletions. The Actions token never gets a tag bypass.

Before merging this versioning migration into `main`, the owner must approve and configure these environment changes:

- Create `release-tag` with deployment restricted to the branch `main`, `arjoh` as its sole required reviewer, and administrator bypass disabled. Leave **Prevent self-review** off so the sole owner can approve the dispatch. Use credentials dedicated to this environment from the existing release app, with repository Contents read/write and the existing creation-only tag bypass.
- Move the `RELEASE_APP_ID` variable and `RELEASE_APP_PRIVATE_KEY` secret from `github-release` to `release-tag` at cutover. Set repository variable `RELEASE_APP_BOT_LOGIN` to the release app's exact bot login, including `[bot]`. Keep the owner's dispatch credentials away from agents and automation.
- Change `github-release` and `pypi` to allow deployment only from stable version tag refs. GitHub environment filters use glob patterns, so select tag pattern `v[0-9]*.[0-9]*.[0-9]*` and keep canonical version validation in the workflow. Preserve the production PyPI Trusted Publisher for owner `arjoh`, repository `buymeapy`, workflow `release.yml`, environment `pypi`. No permanent publishing token is needed.
- Once the removal of the version-bump workflow is on `develop` and any old runs have finished, retire only the dedicated development version app bypass on the `develop` PR/CI ruleset, its `VERSION_APP_ID` and `VERSION_APP_PRIVATE_KEY`, and its installation. Keep the release app and all protections.

Verify the actual environment restrictions at cutover and confirm that the first owner-authorized app tag push starts **Stable release**. If the run does not start, inspect the tag push and workflow state before taking further release action. Leave any incomplete tag in place and recover the original run or artifacts.

## TestPyPI rehearsal

Keep the separate TestPyPI Trusted Publisher for `testpypi.yml` and environment `testpypi`, restricted to `develop` and `rehearsal/testpypi`. The owner can run **TestPyPI rehearsal** against a permitted ref. It builds a test-only PEP 440 development version with the Actions run ID, validates the wheel, verifies both TestPyPI digests and installs the TestPyPI wheel with dependencies sourced from PyPI. It creates no stable tag or GitHub Release. To build the rehearsal artifacts locally without uploading, set `BUYMEAPY_TEST_RUN` to a positive run ID and run `poetry build`.
