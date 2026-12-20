# Contributing

## Development

- Start from `develop` and open a PR into `develop`.
- Do not bump the patch version in ordinary development PRs. CI only requires a valid version on `develop`. After merging, the version workflow commits a Poetry patch bump directly to `develop` if the merge did not increase the version. An explicitly higher major, minor or patch version is preserved. No separate version PR is created.
- Use Python 3.14 for local development and run the formatting, lint, test, and build checks before asking for review. Keep package code compatible with Python 3.12 (including the Black target). Development CI runs on Python 3.12; release CI also tests 3.13 and 3.14.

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
