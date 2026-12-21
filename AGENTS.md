# Repository instructions

- Start from current `develop` in an isolated checkout. Push changes to a dedicated development branch and open a PR against `develop`.
- Follow the verification steps in [CONTRIBUTING.md](CONTRIBUTING.md). Build versions come from full Git history and stable tags.
- Leave merges and release decisions to the repository owner. A rocket on an issue authorizes implementation only. Agents must never dispatch the stable release workflow, approve a release deployment, create or change a tag, merge a PR, or publish a release or package.
- Keep TestPyPI isolated. Test release code locally or with mocks unless the owner explicitly authorizes a TestPyPI publication.
