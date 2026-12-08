# Contributing

## Development

- Start from `develop` and open a PR into `develop`.
- Do not bump the patch version in ordinary development PRs. CI only requires a valid version on `develop`. After merging, the version workflow proposes a Poetry patch bump if the merge did not increase the version. An explicitly higher major, minor or patch version is preserved. The generated version-only PR is exempt from further bumps.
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

## Automatic development version bumps

The post-merge workflow runs only on `develop`. It uses `poetry version patch` and creates a version-only PR rather than pushing to the protected branch. Configure a dedicated GitHub App with repository contents and pull requests write access, `VERSION_APP_ID` and `VERSION_APP_PRIVATE_KEY` in repository settings, so its PR triggers ordinary CI. The app does not need or receive ruleset bypass. Without these credentials the workflow reports the missing setup. The workflow waits for required CI and merges only its own generated version-only PR using the exact expected head SHA and ordinary protected merge. It does not need the repository's Allow auto-merge setting or a ruleset bypass. A failed check, changed head, or outdated base leaves the PR open. This narrow exception does not authorize agents or workflows to merge other PRs. Direct post-merge commits are not permitted by the current ruleset.
