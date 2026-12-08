# Repository instructions

- Start from current `develop` in an isolated checkout. Push changes to a dedicated development branch and open a PR against `develop`.
- Follow the versioning and verification steps in [CONTRIBUTING.md](CONTRIBUTING.md). Do not bump the patch version in ordinary development PRs; the post-merge version workflow handles it. Explicit intentional version increases are allowed.
- Leave merges, releases, release tags, and publishing to the repository owner and the owner-authorized release workflow.

- The dedicated version workflow alone may merge its own generated version-only PR into `develop` after required CI. Agents must not merge PRs.
