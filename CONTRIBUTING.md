# Contributing

## Development

- Start from `develop` and open a PR into `develop`.
- Do not bump the patch version in ordinary development PRs. CI only requires a valid version on `develop`. After merging, the version workflow commits a Poetry patch bump directly to `develop` if the merge did not increase the version. An explicitly higher major, minor or patch version is preserved. No separate version PR is created.
- Use Python 3.14 and run the formatting, lint, test, and build checks in CI before asking for review.

## Stable releases

- `develop` is the default branch. The stable branch `main` starts at the shared initial commit. That baseline precedes the first release.
- A release PR goes from this repository's `develop` into `main`. Repository owner `arjoh` authorizes the release by reviewing the exact changes and green CI, then merging with **Create a merge commit**. The merged version must be strictly higher than the version already on `main`; any major, minor or patch increase is accepted. No additional release-specific bump is required.
- Keep release PRs owner-controlled. Before merging, review the head commit again if `develop` advanced. Any release tag or package publication belongs to the owner-authorized release workflow.

## GitHub rules

The active **Protect main and develop** ruleset requires PRs, up-to-date `verify` checks, resolved review threads, and blocks branch deletion and force pushes. Keep these protections. Split the shared ruleset into separate branch-specific rulesets before granting the dedicated version app a bypass on `develop` only. Keep the existing protections and empty bypass list on `main`.

The following settings require repository administration:

1. Add a `main`-only branch ruleset requiring merge commits for PRs. Keep squash and rebase unavailable on `main`.
2. Restrict updates to `main` in a separate `main`-only ruleset. Where supported, grant PR-only bypass for the update restriction to the repository administrator role after verifying that `arjoh` is its sole holder. Keep the main PR and CI rules in a ruleset with no bypass. If GitHub cannot scope the restriction to the owner, keep release merge access limited to the owner through repository access.
3. Before enabling publication, configure a `v*` tag creation ruleset that admits only the approved release identity. Use a separate tag ruleset to deny updates and deletions so the creation exception cannot bypass immutability.

The required `verify` check validates the release PR source and version. Maintainers should review edits to CI and its policy script as part of normal PR review. The branch and tag settings establish repository permissions. Owner review of the exact PR head establishes release authorization, without requiring the owner to approve their own PR in GitHub.

## Automatic development version bumps

The post-merge workflow uses `poetry version patch` and commits only `pyproject.toml` directly to `develop`. It never opens a version-only PR or pushes to `main`.

Repository administrator setup: install a dedicated GitHub App on this repository with contents write permission only; set `VERSION_APP_ID` and `VERSION_APP_PRIVATE_KEY`. Split the existing shared branch ruleset: retain all main rules with no bypass, retain deletion and non-fast-forward protections on develop without bypass, and put the develop PR and required-check rules in a separate develop-only ruleset with an always-allow bypass for the dedicated version app only. Do not grant the general GitHub Actions identity or the development agent a bypass. Restrict changes to the version workflow through ordinary reviewed PRs. GitHub rulesets cannot restrict the app bypass to a particular file; keep its private key exclusive to the trusted version job. The app-token push triggers normal post-push CI. Never force-push. If a concurrent merge makes the push non-fast-forward, fail safely rather than overwrite changes.

The workflow requires the app and ruleset configuration before it can operate. No exception applies to main or release tags.
