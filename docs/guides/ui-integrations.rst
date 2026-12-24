UI libraries and migration
==========================

``Downloader`` is headless, like ``dcc.Download``: the app supplies its own
buttons, icons, dialogs, and wizard. The component communicates through ordinary
Dash callbacks, so the same download logic can be composed with different UI
libraries without making any of them a runtime dependency.

The repository includes a two-step export example for Dash Bootstrap Components
(DBC), Dash Mantine Components (DMC), and Dash Design Kit (DDK):

.. code-block:: console

   uv sync --locked --group dev --group examples
   uv run --group examples python examples/themed_download.py dbc
   uv run --group examples python examples/themed_download.py dmc

Set ``DASH_DOWNLOADER_SECRET`` to a persistent secret of at least 32 bytes before
starting the app, as described in :doc:`../quickstart`. The example's
``create_app`` function accepts a manager, which registers its Flask blueprint.
It uses a small repeatable, in-memory sample report; real applications should
authorize descriptor creation and use an appropriate provider.

The DBC example uses the Bootstrap CDN stylesheet; applications can supply a
local or different compatible stylesheet instead. The DMC example includes a
``MantineProvider``. To try the DDK layout, install and license Dash Design Kit
in the Python environment alongside the project, then run
``python examples/themed_download.py ddk`` in that environment. **DDK is not
available in the project's public CI and this example has not been verified
against a licensed installation.** DDK is not included in the examples group.

Customizing controls and wizard steps
-------------------------------------

Change the controls in ``examples/themed_download.py`` to use your application's
components, icons, theme properties, and wizard steps. They are host-app
components, not props rendered by ``Downloader``. The example uses a ``dcc.Store``
for the current step, sends a new descriptor to ``download`` on confirmation,
and increments ``abort_count`` on cancellation.

The progress callback reads ``status``, ``progress_bytes``, ``total_bytes``, and
``error``. It hides the percentage bar when the total is unknown and shows bytes
instead. Use an indeterminate indicator if your UI library provides one. Errors
and cancellation should remain visible and keyboard-accessible. Streamed
downloads can be cancelled, but are buffered in browser memory; native
``completed`` means only that the browser download was triggered. See
:doc:`component` for the full lifecycle and limitations.

Migrating from ``dcc.Download``
-------------------------------

``dcc.Download`` receives ``data`` containing content and a filename. Binary
helpers such as ``dcc.send_file`` encode content into the callback response.
``Downloader`` instead receives a ``download`` descriptor, and the browser
fetches bytes separately. It is not a drop-in replacement:

.. code-block:: python

   # Existing callback output: Output("download", "data")
   return dcc.send_file("exports/report.csv")

.. code-block:: python

   # Configure DownloadManager(..., local_root="exports") and register its blueprint.
   # New callback output: Output("download", "download")
   return downloads.stream_file("report.csv")

For generated text or bytes, use ``stream_generator``; pass a factory for a
repeatable download. ``stream_dataframe`` streams CSV in chunks, not every
format supported by ``dcc.send_data_frame``. For Excel or other formats, generate
a file in approved storage or use an appropriate provider or direct signed URL.
Changing to ``stream_generator`` does not make an already materialized object
memory-efficient. Generator sources are process-local; see
:doc:`deployment` for multi-worker options.

The example's standalone server disables Werkzeug's normal access log to avoid
logging ticket paths. Configure application servers, proxies, and observability
separately so bearer URLs and secrets are not logged.
