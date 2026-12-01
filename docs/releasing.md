# Release process

The initial package version is 0.1.0. Publication requires a PyPI account and ownership/availability of the name `h-rots`; the repository alone does not register the name.

1. Confirm the CI checks are green and update `pyproject.toml` and CHANGELOG.md for the release.
2. Sign in to PyPI, open https://pypi.org/manage/account/publishing/ and add a pending Trusted Publisher (for an existing project, use its publishing settings).
   - PyPI project name: `h-rots`
   - Owner: `hallymgitoslab`
   - Repository: `H-ROTS`
   - Workflow: `publish.yml`
   - Environment: `pypi`
3. In GitHub Settings → Environments, configure `pypi` with appropriate protection rules. Limit publishing to approved release tags and maintainers.
4. Create a GitHub release from the tested main commit, with a tag matching the version (e.g. `v0.1.0`).

The publish workflow checks the tag, builds and checks the distributions, installs and tests the wheel, then uses OIDC-based Trusted Publishing. No API token is required or stored. Publishing is not triggered by ordinary pushes. Do not create a release before configuring PyPI.

After a successful workflow, verify `python -m pip install h-rots` in a fresh environment. See https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/.
