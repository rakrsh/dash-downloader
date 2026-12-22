Framework adapters
==================

The download manager and provider logic are framework-independent. An adapter
connects an HTTP request to ticket verification and streams the resulting bytes.

Flask and Dash
--------------

Register the blueprint on the Flask server. Its URL prefix is taken from
``DownloaderConfig.url_prefix`` (``/_dash_downloader`` by default):

.. code-block:: python

   from dash_downloader.adapters.flask import create_blueprint

   app.server.register_blueprint(create_blueprint(downloads))

The route accepts ``GET``. It maps expired tickets to ``410 Gone``, invalid
tickets or forbidden paths to ``403 Forbidden``, unavailable sources to
``404 Not Found``, and unsatisfiable local ranges to ``416 Range Not
Satisfiable``.

ASGI
----

Mount :class:`dash_downloader.adapters.asgi.DownloadASGI` in an ASGI application:

.. code-block:: python

   from dash_downloader.adapters.asgi import DownloadASGI

   download_app = DownloadASGI(downloads)

An ASGI framework can mount the application at the root or at a subpath. If the
mounting framework preserves the prefix in ``scope["path"]``, set
``path_prefix`` to the full path prefix expected by the download app:

.. code-block:: python

   download_app = DownloadASGI(downloads, path_prefix="/api/_dash_downloader")

The ASGI application accepts ``GET`` and ``HEAD``. It is intentionally a small
adapter and uses synchronous provider iterators; filesystem reads or slow
generator work therefore execute in the event loop. For high-concurrency ASGI
deployments, use a framework-specific adapter that offloads blocking iteration
or serve large objects from asynchronous/shared storage.

Custom adapters
---------------

An adapter can call ``DownloadManager.serve(ticket, range_header)`` to verify a
ticket and obtain a :class:`dash_downloader.descriptors.DownloadTransfer`. It
should map ``InvalidTicket`` to an authorization response and
``ExpiredTicket`` to a gone response; stream the provider's ``iter_bytes``
iterator without collecting the entire body.

The standard adapters set ``Content-Disposition``, ``Content-Type``,
``Cache-Control: no-store``, ``X-Content-Type-Options: nosniff``, and
``X-Accel-Buffering: no``. For known sizes, they set ``Content-Length`` and an
``Accept-Ranges`` indication. See :doc:`deployment` for reverse-proxy behavior.

.. figure:: ../_static/range-request.svg
   :alt: Request flow showing HMAC ticket verification before provider access and HTTP 200, 206, or 416 outcomes for local-file byte ranges.
   :align: center
   :width: 100%

   Only local files support byte ranges; generated streams are returned as
   complete responses.
