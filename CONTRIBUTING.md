# Contributing

## Development

- Start from `develop` and open a PR into `develop`.
- Normally increment the patch version in `pyproject.toml` for development PRs. CI only requires a valid version on `develop`; parallel PRs may retain the same version and minor or major bumps are allowed.
- Use Python 3.14 and run the formatting, lint, test, and build checks in CI before asking for review.

## Stable releases

- `develop` is the default branch. The stable branch `main` starts at the shared initial commit. That baseline precedes the first release.
- A release PR goes from this repository's `develop` into `main`. Repository owner `arjoh` authorizes the release by reviewing the exact changes and green CI, then merging with **Create a merge commit**. The merged version must be strictly higher than the version already on `main`; any major, minor or patch increase is accepted. No additional release-specific bump is required.
- Keep release PRs owner-controlled. Before merging, review the head commit again if `develop` advanced. Any release tag or package publication belongs to the owner-authorized release workflow.

## GitHub rules

The active **Protect main and develop** ruleset requires PRs, up-to-date `verify` checks, resolved review threads, and blocks branch deletion and force pushes. Keep it active and keep its bypass list empty.

The following settings require repository administration:

1. Add a `main`-only branch ruleset requiring merge commits for PRs. Keep squash and rebase unavailable on `main`.
2. Restrict updates to `main` in a separate `main`-only ruleset. Where supported, grant PR-only bypass for the update restriction to the repository administrator role after verifying that `arjoh` is its sole holder. Keep the shared PR and CI rules in the existing ruleset with no bypass. If GitHub cannot scope the restriction to the owner, keep release merge access limited to the owner through repository access.
3. Before enabling publication, configure a `v*` tag creation ruleset that admits only the approved release identity. Use a separate tag ruleset to deny updates and deletions so the creation exception cannot bypass immutability.

The required `verify` check validates the release PR source and version. Maintainers should review edits to CI and its policy script as part of normal PR review. The branch and tag settings establish repository permissions. Owner review of the exact PR head establishes release authorization, without requiring the owner to approve their own PR in GitHub.
