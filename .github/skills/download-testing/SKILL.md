---
name: download-testing
description: Test download sources, HTTP adapters, and browser behavior. Use when adding or debugging downloader tests.
---

## Trace and reproduce

1. Follow the change through `descriptors.py`, the provider, both adapters, and
   `src/ts/hooks/useStreamDownloader.ts` as applicable. Read the corresponding
   existing tests before adding cases. Reproduce a reported failure first.
2. Select the lowest useful layer: `tests/unit` for configuration, signing,
   providers, ranges, and descriptors; `tests/integration` for Flask and ASGI
   responses; `tests/e2e` for Dash/browser behavior. Shared HTTP behavior should
   be tested through both adapters when applicable.

## Choose focused cases

- For local files, exercise bytes, content length, root confinement, and relevant
  single-range success or rejection. For generators, distinguish repeatable
  factories from one-shot iterators and known from unknown sizes.
- For ticket or HTTP error changes, verify the expected status and safe headers;
  never print secrets, tickets, or presigned URLs. Use controlled clocks for
  expiry and deterministic data rather than timing or random assumptions.
- For browser changes, use the local `dash_server` fixture and Playwright's
  `expect_download` and explicit state waits. Cover mode selection, progress,
  abort, repeat requests, or errors only as relevant to the change. Native
  `completed` means the browser was triggered, not that saving finished. Verify
  `effective_mode` distinguishes native handoff from streamed transfer, and test
  preparation, live byte feedback, cancellation, and HTTP failures in examples
  that expose those states.
- Avoid external services, fixed ports, arbitrary sleeps, and tests that only
  mirror implementation details. Use `tmp_path` and injected clients as needed.

## Validate

Run `uv run pytest tests/unit tests/integration` or narrower selectors. For
frontend changes run `npm run typecheck` and `npm run build`. For browser tests,
build the bundle, install Chromium with `uv run playwright install chromium`
if necessary, then run `uv run pytest tests/e2e`. CI installs Chromium system
dependencies on Linux with `--with-deps`.

Report the commands and results, including untested Python versions, platforms,
or browsers. Do not claim a browser flow was verified from an adapter test alone.
