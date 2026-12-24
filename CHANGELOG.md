# Changelog

## 0.1.0 - Stable

This release adds a complete streaming-download stack for Dash applications.

### Downloading and transfer modes

- Added the headless `Downloader` component for stream, native, and automatic
  browser transfers.
- Added repeatable and one-shot generator sources, root-confined local files,
  DataFrame-to-CSV streaming, custom providers, and signed presigned URLs.
- Added browser progress, speed, byte counts, cancellation, repeat transfers,
  and HTTP error reporting.
- Added `effective_mode` so applications can distinguish streamed feedback from
  native browser handoff.
- Fixed native completion feedback so it means browser handoff, not confirmed
  saving, and fixed missing `Content-Length` handling for browser downloads.

### UI integration

- Added DBC, DMC, and headless host-UI examples, including migration guidance
  for applications moving from `dcc.Download`.
- Added a comprehensive export example and a large-download example covering
  CSV, gzip, Excel, ZIP, Parquet, PNG, pattern-matching IDs, and shared exports.
- Kept all visual controls in the host application rather than inside the
  `Downloader` component.

### Security

- Added HMAC-SHA256 signed, short-lived download tickets and constant-time
  signature verification.
- Protected local files with resolved-root confinement and safe response headers.
- Added single-range handling, no-store caching, and bearer-ticket deployment
  guidance.
- Added CodeQL SAST, pip/npm dependency audits, weekly security checks, and
  CycloneDX Python/npm SBOM artifacts.
- Added Python 3.10-3.14 support and fixed the Windows Python 3.10 signing test.

### CI and release automation

- Added Linux and Windows unit, integration, browser, and package CI coverage.
- Added strict versioned Sphinx builds, pinned reusable GitHub Actions, SBOM
  artifacts, wheel/sdist validation, clean-environment imports, and trusted
  publishing to PyPI.
- Added development and stable documentation editions, using `dev` for
  development and semantic versions such as `v0.1.0` for stable releases.
