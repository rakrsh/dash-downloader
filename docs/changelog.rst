Changelog
=========

The repository's release history is maintained in
`CHANGELOG.md <https://github.com/rakrsh/dash-downloader/blob/main/CHANGELOG.md>`_.

0.1.0
-----

**0.1.0** is the first stable release of ``dash-downloader``.

What is included
~~~~~~~~~~~~~~~~

* Signed, short-lived download descriptors for local files, generated streams,
  DataFrame CSV exports, custom providers, and presigned URLs.
* Stream, native, and automatic browser transfer modes with progress, speed,
  cancellation, repeat transfers, and HTTP failure reporting.
* Flask and ASGI adapters with local-root confinement, range support, and safe
  response headers.
* Host-owned DBC, DMC, and headless UI integrations, plus migration guidance
  for ``dcc.Download`` applications.
* Comprehensive download examples for CSV, Excel, JSON, ZIP, PNG, Parquet,
  gzip, large chunked streams, and pattern-matching controls.
* Python 3.10-3.14 support, CodeQL SAST, dependency audits, CycloneDX SBOMs,
  strict documentation builds, and clean wheel/sdist validation.

Native download behavior
~~~~~~~~~~~~~~~~~~~~~~~~

Native mode hands the download to the browser but cannot observe the browser's
save confirmation. Stream mode reports byte progress and cancellation, but
buffers the complete Blob in browser memory. Use the host application's
``effective_mode`` output to present the appropriate status.
