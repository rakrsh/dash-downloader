Development
===========

Environment
-----------

The project uses ``uv`` for Python dependencies and npm for the TypeScript bundle:

.. code-block:: console

   uv sync --group dev --group docs --group examples
   npm ci

Build the browser bundle before testing Dash pages:

.. code-block:: console

   npm run typecheck
   npm run build

Checks
------

.. code-block:: console

   uv run ruff check .
   uv run ruff format --check .
   uv run mypy src/dash_downloader
   uv run pytest tests/unit tests/integration
   uv run --group examples playwright install chromium
   uv run --group examples pytest tests/e2e
   uv run --group docs sphinx-build -b html -W --keep-going docs docs/_build/html
   uv build

The browser end-to-end tests require the Chromium browser installed by Playwright.
Python tests cover configuration, ticket signing, local and generated sources,
DataFrame CSV output, custom providers, the S3 URL helper, response headers, and
Flask/ASGI status and streaming behavior. Browser tests exercise stream, native,
and automatic transfer modes, direct signed URLs, progress, cancellation,
repeatability, and HTTP failure reporting.

The themed UI browser tests also require the examples group. Install it with
``uv sync --locked --group dev --group examples`` and run
``uv run --group examples pytest tests/e2e``. DDK cases are skipped when the
licensed package is not installed; use an environment containing DDK and run
pytest without resynchronizing it to exercise those cases.

Security checks and SBOMs
-------------------------

The security workflow runs CodeQL's security-extended queries for Python,
JavaScript/TypeScript, and GitHub Actions on pull requests, pushes to ``main``,
and weekly. Results appear in GitHub code scanning; configure branch protection
to require checks before merging. It also audits the locked Python dependencies
on Linux with Python 3.10 through 3.14 and the npm lockfile, including development
dependencies. Platform-specific Python dependencies not installed on Linux are
not covered by this audit. The Python 3.10 environment is audited from Python
3.12 because the audit tool's cache dependency has no patched release supporting
Python 3.10. Run the dependency checks locally on Python 3.11 or newer with:

.. code-block:: console

   uv run --locked --all-extras --all-groups pip-audit --skip-editable
   npm audit --audit-level=low

The workflow uploads CycloneDX SBOMs as an artifact, and release builds attach
them to the GitHub release. The Python SBOM covers locked runtime dependencies
and all optional extras across supported environments; the npm SBOM covers the
lockfile, including frontend build dependencies. These inventories describe
the lockfiles, not every dependency that a downstream installation might resolve
or the exact contents of the bundled JavaScript. Python SBOM export is a uv
preview feature. Dependabot alerts and security updates are separate GitHub
repository settings.

Copilot customization
---------------------

The root ``AGENTS.md`` points assistants to repository-wide guidance in
``.github/copilot-instructions.md``. Custom agents and task-specific skills for
testing and release readiness are in ``.github/agents`` and ``.github/skills``.
Availability and automatic loading depend on the assistant and client.

Documentation conventions
-------------------------

Documentation sources are reStructuredText files under ``docs/``. Use Sphinx
directives for API references and code examples, and keep public behavior
descriptions consistent with :doc:`guides/component` and
:doc:`guides/security`.

Run the strict Sphinx build before submitting changes. A warning is treated as an
error in CI so broken cross-references, invalid directives, and missing API
symbols are caught early.

Versioned documentation
-----------------------

The published site has a development edition built from ``main`` and one edition
for each stable semantic-version Git tag (for example ``v0.1.0``). Prerelease
tags are excluded. The build requires the relevant refs locally:

.. code-block:: console

   git fetch --all --tags
   uv run --group docs python scripts/build_versioned_docs.py

The script writes all editions and a version manifest under
``docs/_build/versioned``. Its root ``index.html`` redirects to ``dev/index.html``.
Pull-request validation runs both the strict single-version build and the
versioned build, using the pull-request revision as the development edition.
The single-version ``sphinx-build`` command remains useful for fast local edits.
