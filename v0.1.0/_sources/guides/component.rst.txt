Downloader component
====================

The Dash :class:`dash_downloader.ui.Downloader` component has no visible UI. It
performs a download and reports state through Dash properties. Build a status
strip, notification, or drawer using the design system already used by your app.

.. figure:: ../_static/component-status.svg
   :alt: Example app-owned downloads panel showing a streaming report with progress and cancel control, a completed archive, and an expired export with a regenerate action.
   :align: center
   :width: 100%

   Example presentation built by the host application; the Downloader component
   itself renders no visible chrome.

Starting and repeating a download
---------------------------------

Return a descriptor to the ``download`` property from a callback. A new
``request_id`` starts a new operation; reusing the same descriptor does not
re-trigger a completed or failed request.

.. code-block:: python

   @app.callback(
       Output("download", "download"),
       Input("export", "n_clicks"),
       prevent_initial_call=True,
   )
   def export_file(_: int) -> dict[str, object]:
       return downloads.stream_file("report.csv")

Use a new callback output descriptor to download the same content again. Manager
descriptors generate a new UUID request ID automatically.

Transfer modes
--------------

The ``mode`` prop accepts:

``"stream"``
   Fetch the resource with the Streams API, report progress, and save the
   downloaded bytes using a temporary Blob URL. The browser buffers the response
   before saving it, so very large transfers can use substantial browser memory.

``"native"``
   Trigger an ordinary browser download using an anchor. This avoids collecting
   a Blob in JavaScript, but the page cannot observe byte progress or reliably
   know when the browser has finished saving the file.

``"auto"``
   Stream if the descriptor's size is unknown or no larger than
   ``auto_threshold_bytes``; use native mode when a known size is greater than
   that threshold. The default threshold is 50 MiB.

The component ``mode`` sets the default for all descriptors. A descriptor can
override it with its optional ``mode`` field. Presigned URL descriptors select
native mode.

.. figure:: ../_static/transfer-modes.svg
   :alt: Comparison of stream, native, and auto download modes, including progress and cancellation behavior and the default size threshold.
   :align: center
   :width: 100%

   In ``auto`` mode, an unknown size or a size at or below 50 MiB selects
   streaming; a larger known size selects a native browser download.

Props
-----

.. list-table::
   :header-rows: 1
   :widths: 23 18 59

   * - Property
     - Direction
     - Description
   * - ``id``
     - Input
     - Required Dash component identifier, either a string or a
       pattern-matching ID dictionary.
   * - ``download``
     - Input
     - Descriptor with ``url``, ``filename``, unique ``request_id``, optional
       ``size_bytes``, and optional per-request ``mode``.
   * - ``mode``
     - Input
     - Default transfer mode: ``auto``, ``stream``, or ``native``.
   * - ``effective_mode``
     - Output
     - The mode selected for the current request, ``stream`` or ``native``.
       This reflects descriptor overrides and automatic mode selection.
   * - ``auto_threshold_bytes``
     - Input
     - Maximum known size streamed in ``auto`` mode. Defaults to 52,428,800.
   * - ``progress_throttle_ms``
     - Input
     - Minimum interval between byte-progress prop updates. Defaults to 200 ms.
   * - ``abort_count``
     - Input
     - Increment to cancel the current streamed request. Start at zero.
   * - ``status``
     - Output
     - One of ``idle``, ``pending``, ``downloading``, ``completed``, ``aborted``,
       or ``error``.
   * - ``progress_bytes``
     - Output
     - Bytes received by the streaming component so far. Native mode reports
       zero because its transfer cannot be observed.
   * - ``total_bytes``
     - Output
     - Known streaming total size, or ``None`` if it is unknown or native mode
       is active.
   * - ``speed_bps``
     - Output
     - Approximate average bytes per second for streaming mode.
   * - ``error``
     - Output
     - Error message for an unsuccessful fetch; otherwise ``None``.

Status lifecycle
----------------

Streaming requests normally move through ``pending``, ``downloading``, then
``completed``. A user cancellation reports ``aborted``. Fetch errors, HTTP
errors, and exhausted retries report ``error``. The first status is ``idle``.

For HTTP failures, the error text includes the status code (for example
``Download failed with HTTP 410``). The component retries network errors and
server errors up to three attempts with a short exponential delay. It does not
retry client errors.

Native mode reports that a download was triggered as ``completed`` immediately;
it does not indicate that the transfer or save operation has actually finished.
It cannot report HTTP errors after handoff. Use ``effective_mode`` to present
this as a browser handoff, rather than a completed transfer.

Progress UI example
-------------------

Bind component outputs to a status label and progress element:

.. code-block:: python

   html.Div(
       [
           Downloader(id="download"),
           html.Div(id="download-status", **{"aria-live": "polite"}),
           html.Progress(id="download-progress", max=100, value=0),
       ]
   )

   @app.callback(
       Output("download-status", "children"),
       Input("download", "status"),
       Input("download", "effective_mode"),
       Input("download", "progress_bytes"),
       Input("download", "total_bytes"),
       Input("download", "speed_bps"),
       Input("download", "error"),
   )
   def show_download(status, mode, received, total, speed, error):
       if status == "error":
           return error or "Download failed"
       if mode == "native" and status == "completed":
           return "Handed off to your browser; check its downloads for progress."
       if mode == "stream" and status == "completed":
           return "Ready; your browser was asked to save the file."
       if status == "downloading" and total:
           return f"{(received or 0) / total:.0%} at {(speed or 0) / 1_000_000:.1f} MB/s"
       return status or "Ready"

Update the progress element's ``value`` separately if you want a determinate
percentage. When the total is unknown, show an indeterminate indicator instead.
Progress prop updates are throttled to reduce callback traffic; do not announce
every byte update to assistive technology. Use ``aria-live="polite"`` for
meaningful status changes.

Cancellation
------------

Increment ``abort_count`` to cancel the active fetch. For example, a cancel
callback can return ``abort_count + 1``. Cancellation applies to streamed
requests; an already-triggered native browser download cannot be cancelled by
this component.

Limitations
-----------

* A streamed download is accumulated in browser memory as Blob parts before
  saving; choose native mode for very large known files when live progress is
  unnecessary.
* Browser download and filename behavior may vary by browser and origin.
* Native downloads cannot report actual bytes or completion back to Dash.
