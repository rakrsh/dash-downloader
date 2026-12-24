# Repository guidance

`dash-downloader` moves download bytes through an HTTP endpoint or direct URL
instead of embedding them in Dash callback JSON. Its Dash component is headless.

## Find the relevant code

- `src/dash_downloader/descriptors.py`: `DownloadManager`, descriptor creation,
  ticket verification and provider selection; `config.py` holds transfer settings.
- `providers/`: the `StorageProvider` contract and local, generator, and S3
  helpers. `adapters/flask.py` and `adapters/asgi.py` turn transfers into HTTP
  responses; `headers.py` owns range parsing and response headers.
- `signing.py` handles tickets. `ui.py` defines Dash component props;
  `src/ts/hooks/useStreamDownloader.ts` implements browser transfers and status.
  Keep the Python and TypeScript component props consistent.
- `tests/unit`, `tests/integration`, and `tests/e2e` cover isolated behavior,
  adapters, and browser flows. `tests/e2e/conftest.py` supplies a local Dash app.
- `docs/` contains user guides and API reference. `pyproject.toml` and `uv.lock`
  define Python dependencies; `package.json` and `package-lock.json` define the
  frontend toolchain. `.github/workflows/` contains CI, docs, and release gates.

## Contracts and boundaries

- Preserve Python 3.10 compatibility and public descriptor, provider, and adapter
  contracts. Keep Flask and ASGI behavior consistent where applicable.
- Descriptors contain a URL, filename, request ID, and optional size and mode.
  A new request ID starts a transfer; direct signed URLs bypass the adapters.
  `stream` buffers browser Blob parts; `native` reports trigger, not save,
  completion. `auto` selects a mode using the known size and threshold.
- Tickets are bearer credentials: claims are signed, not encrypted. Never log
  ticket URLs, presigned URLs, secrets, or sensitive claims. Preserve local-root
  confinement, safe response headers, expiry, and single-range behavior.
- Generator sources are process-local; iterators may be one-shot, while factories
  can be repeatable. ASGI currently consumes synchronous provider iterators on
  the event loop. Do not silently change these deployment semantics.
- Edit TypeScript sources, not `src/dash_downloader/dash_downloader.min.js`
  directly; regenerate the bundle with `npm run build` when frontend code changes.
  Update relevant guides and API docs when public behavior changes.

## Setup and checks

Run commands from the repository root. Set up dependencies when needed with
`uv sync --locked --group dev` and `npm ci`; documentation tools require
`uv sync --locked --group docs` on Python 3.11.5 or newer. Preserve the existing
worktree and do not install dependencies or regenerate artifacts unnecessarily.

- Python: `uv run pytest tests/unit tests/integration`; for a focused change,
  select the affected file or test. Use `uv run ruff check .`,
  `uv run ruff format --check .`, and `uv run mypy src/dash_downloader`.
- Frontend: `npm run typecheck` and `npm run build`.
- Browser: build the frontend, install Chromium with
  `uv run playwright install chromium` if needed, then run `uv run pytest tests/e2e`.
- Docs: `uv run --group docs sphinx-build -b html -W --keep-going docs docs/_build/html`.
- Packaging: `uv build` and `uvx twine check dist/*`.

Add focused, deterministic tests for changed behavior. Check the current
workflows and `docs/development.rst` for full gates and platform-specific
requirements. Report checks not run rather than assuming they pass.
