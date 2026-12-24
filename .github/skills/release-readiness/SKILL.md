---
name: release-readiness
description: Assess release readiness for dash-downloader. Use when reviewing a release candidate or release pipeline.
---

## Establish the candidate

Record the candidate commit, worktree state, and intended tag/version. Read
`pyproject.toml`, `package.json`, `.github/workflows/ci.yml`, `release.yml`, and
`docs.yml`. Check CI results for the exact commit, for example
`gh run list --commit <sha>`, and inspect failed jobs. Distinguish a missing run
or inaccessible setting from a passing check.

## Check release gates

- Confirm package metadata, the runtime `__version__`, package.json, docs, and
  the intended release tag all agree. Mark the development/docs edition as
  `dev`; stable tags use their semantic version.
- Compare the intended tag to the Python package version and check supported
  versions against the actual CI matrix. Check that release documentation and
  generated frontend bundle match the candidate; avoid overwriting user changes.
- Review the workflow's locked dependencies, audits, tests, documentation build,
  wheel/sdist checks, clean installation checks, and publish conditions. Check
  `docs/development.rst` for local commands and setup.
- Run feasible checks for the candidate, including relevant unit, integration,
  and browser tests; Ruff, mypy, TypeScript, dependency audits, strict Sphinx,
  `uv build`, and `uvx twine check dist/*`. Run environment or network-dependent
  checks only when available; preserve their failures rather than masking them.
- Verify wheel and sdist installation and imports in clean environments when
  possible. A local build does not verify GitHub permissions, PyPI trusted
  publishing, all supported platforms, or the release workflow itself.
- Confirm macOS is intentionally excluded unless coverage is required. Current
  release policy uses Ubuntu and Windows for CI matrices.
- Verify `workflow_dispatch` is present for manually dispatchable workflows.
- Verify every `uses:` action reference is pinned to a full immutable commit SHA.

## Report

Give a readiness verdict and actionable blockers with evidence and references.
List passed, failed, and unverified checks separately, including reasons for
omissions. Do not create tags, publish, or modify remote state unless requested.
