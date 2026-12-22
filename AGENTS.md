# Repository instructions

- Start from current `develop` in an isolated checkout. Push changes to a dedicated development branch and open a PR against `develop`.
- Follow the verification steps in [CONTRIBUTING.md](CONTRIBUTING.md). Build versions come from full Git history and stable tags.
- Agents may review PRs and merge PRs targeting `develop` only at the repository owner's explicit request, after all required CI checks pass and subject to existing branch protections. A rocket on an issue authorizes implementation only, not a merge.
- Agents may prepare release PRs targeting `main`, but merging into `main` and all production release decisions and actions remain exclusively with the repository owner. Agents must never dispatch the stable release workflow, approve a release deployment, create or change a release tag, or publish a production release or package. Never bypass or weaken existing branch, tag, or environment protections.
- Keep TestPyPI isolated. Test release code locally or with mocks unless the owner explicitly authorizes a TestPyPI publication.
