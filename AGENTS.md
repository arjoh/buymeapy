# Repository instructions

- Start from current `develop` in an isolated checkout. Push changes to a dedicated development branch and open a PR against `develop`.
- Follow the versioning and verification steps in [CONTRIBUTING.md](CONTRIBUTING.md). Do not bump the patch version in ordinary development PRs; the post-merge version workflow handles it. Explicit intentional version increases are allowed.
- Leave merges, releases, release tags, and publishing to the repository owner and the owner-authorized release workflow.

- Only the dedicated version workflow, authenticated as the `buymeapy-development-version` GitHub App, may directly commit the automatic version bump to `develop`. Agents must not directly push to protected branches or merge PRs.
