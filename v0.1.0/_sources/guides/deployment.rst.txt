Deployment and operations
=========================

Secrets and workers
-------------------

Use a stable secret across all workers and instances. Set
``ticket_ttl_seconds`` to balance user experience and exposure if a URL leaks:

.. code-block:: python

   config = DownloaderConfig(
       secret_key=os.environ["DASH_DOWNLOADER_SECRET"],
       ticket_ttl_seconds=180,
       chunk_size=128 * 1024,
       url_prefix="/_dash_downloader",
   )

The default chunk size is 64 KiB. Changing it affects server-side reads and
generator chunk splitting; benchmark with representative workloads before
increasing it.

Process-local generated content
-------------------------------

Generator providers retain their sources in process memory. The ticket only
contains a provider key, so another worker cannot resolve it. With multiple
workers, requests may be routed to a worker that did not create the descriptor.
Use one of these approaches:

* Store generated output in shared storage and issue a local/shared-storage
  descriptor through a suitable provider.
* Implement a :class:`dash_downloader.providers.base.StorageProvider` backed by a
  shared database or object store.
* Generate an object-store presigned URL and return
  :func:`dash_downloader.signed_url_download`.

For repeatable downloads, pass a factory that can regenerate the output. A
one-shot iterable is not rewound after it has been consumed.

Reverse proxies and load balancers
----------------------------------

The standard adapters stream responses and emit ``X-Accel-Buffering: no``. Verify
that your proxy:

* Does not buffer or fully spool streaming responses before forwarding them.
* Forwards the ``Range`` request header and ``Accept-Ranges`` response header.
* Preserves ``Content-Length`` and ``Content-Range`` for local file ranges.
* Allows long enough idle and total response timeouts for the largest transfer.
* Does not log full ticket paths or query strings containing provider presigned
  credentials.

The local provider supports one byte range per request. A valid range produces
``206 Partial Content``; an invalid or unsatisfiable range produces
``416 Range Not Satisfiable`` with ``Content-Range: bytes */<size>``. Multiple
ranges are not supported. Generated streams do not implement ranges.

Status codes
------------

.. list-table::
   :header-rows: 1
   :widths: 18 28 54

   * - Status
     - Meaning
     - Typical action
   * - ``200``
     - Full download response.
     - Stream or save the response.
   * - ``206``
     - Requested local-file byte range.
     - Consume the returned interval.
   * - ``403``
     - Invalid signature, unknown provider, or forbidden path.
     - Check that the descriptor is unmodified and the request is authorized.
   * - ``404``
     - Source missing or generator no longer registered.
     - Recreate the descriptor; confirm the correct worker or storage.
   * - ``410``
     - Ticket expired.
     - Ask the app to create a fresh descriptor.
   * - ``416``
     - Range cannot be served.
     - Request a valid range or omit ``Range``.
   * - ``5xx``
     - Application or upstream failure.
     - Check server logs without recording the ticket itself.

When running under ASGI, note that the built-in adapter calls synchronous file and
generator iterators from the event loop. Offload blocking work or use an
asynchronous framework-specific adapter for high-concurrency deployments.

Container and serverless environments
-------------------------------------

Local-file downloads require files to exist at the configured root on the worker
handling the request. Ephemeral serverless filesystems and independently scaled
containers are not shared storage. Use a shared provider or presigned object URL
when files must survive worker changes or outlive an instance.

Package and benchmark checks
----------------------------

Build the package and compare transfer memory behavior with Dash's base64 helper:

.. code-block:: console

   uv build
   uv run python benchmarks/bench_vs_dcc_download.py --size-mb 64

The benchmark is local and illustrative; it does not model network, reverse
proxy, browser memory, or production worker concurrency.
