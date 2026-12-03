# Release process

The package version in `pyproject.toml` is the single source of truth for the distribution and the installed Python/CLI version. The next release target is `0.1.2` (Git tag `v0.1.2`).

## Before release

1. Update `pyproject.toml` and `CHANGELOG.md` together on `main`.
2. Confirm that the target version has not already been published on PyPI and that the release tag does not already exist.
3. Confirm that Library CI is green for the exact commit to release. CI builds and checks the distributions, installs the wheel, and runs the regression suite across Python 3.10–3.13 on Linux, Windows and macOS.
4. Optionally verify locally in a fresh environment:

   ```bash
   python -m pip install build twine
   python -m build
   python -m twine check dist/*
   python -m pip install dist/h_rots-0.1.2-py3-none-any.whl
   python -m unittest discover -s tests -v
   h-rots --version
   ```

   Use a clean build directory and adjust the wheel filename for subsequent releases.

## PyPI Trusted Publishing

Verify the existing project's Trusted Publisher in its publishing settings (or configure a pending publisher for a new project at https://pypi.org/manage/account/publishing/):

- PyPI project name: `h-rots`
- Owner: `hallymgitoslab`
- Repository: `H-ROTS`
- Workflow: `publish.yml`
- Environment: `pypi`

In GitHub Settings → Environments, configure appropriate protection rules for `pypi`. Limit publishing to approved release tags and maintainers. Do not publish before this configuration is verified.

## Publish

Create a GitHub release from the tested `main` commit using the tag `v0.1.2`, or the corresponding tag for future versions. Include the relevant changelog entries in the release notes.

The publish workflow checks that the tagged commit belongs to main history and that the release tag exactly matches the package version. It builds and checks the distributions, installs and tests the wheel, then publishes using OIDC-based Trusted Publishing. No API token is required or stored. Ordinary pushes do not trigger publication.

After the publish workflow succeeds, verify installation in a fresh environment:

```bash
python -m pip install h-rots==0.1.2
h-rots --version
python -c "import h_rots; assert h_rots.__version__ == '0.1.2'"
```

For subsequent releases, replace the example version with the version being released. See https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/.
