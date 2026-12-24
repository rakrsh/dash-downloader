Download sources
================

All manager methods return a JSON-serializable descriptor. Assign it to the
component's ``download`` property; do not return file bytes from a Dash callback.
See :doc:`../quickstart` for a complete application.

Local files
-----------

Configure ``local_root`` when creating the manager. Relative paths are resolved
inside that root; absolute paths are accepted only when they resolve inside the
same root.

.. code-block:: python

   from pathlib import Path

   downloads = DownloadManager(config, local_root=Path("exports"))
   descriptor = downloads.stream_file(
       "reports/quarterly.csv",
       filename="quarterly-report.csv",
   )

The implementation resolves symlinks before checking containment, so a symlink
that points outside the configured root is rejected. The root must already exist
and be a directory. Local files support a single HTTP byte range, which allows
clients to request a portion of the file.

Generated content
-----------------

``stream_generator`` accepts an iterable of ``bytes`` or ``str`` chunks:

.. code-block:: python

   def rows():
       yield "id,name\n"
       for row_id, name in query_rows():
           yield f"{row_id},{name}\n"

   descriptor = downloads.stream_generator(rows(), filename="users.csv")

Strings are encoded as UTF-8. Each supplied chunk is split into bounded chunks
before it is yielded to the response. The default chunk size is 64 KiB and can be
changed using :class:`dash_downloader.config.DownloaderConfig`.

Repeatable and one-shot sources
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

For a source that can be downloaded more than once, pass a factory that creates a
fresh iterable each time:

.. code-block:: python

   descriptor = downloads.stream_generator(
       lambda: (encode_row(row) for row in query_rows()),
       filename="users.jsonl",
   )

A generator object is consumed on its first download and is not rewound for a
retry. Generator sources are held in process-local memory until their ticket
expires; they are not shared across worker processes. Prefer a repeatable factory
when the descriptor might be retried or fetched more than once.

Known size
~~~~~~~~~~

Provide ``size_bytes`` if the generated content length is known:

.. code-block:: python

   descriptor = downloads.stream_generator(
       make_chunks,
       filename="archive.zip",
       size_bytes=archive_size,
   )

This lets the component report a determinate total and allows ``auto`` mode to
make its transfer decision. The value is metadata: the manager does not count
generated output to verify that it matches the declared size.

DataFrame to CSV
----------------

``stream_dataframe`` accepts a pandas-like object that implements ``len``,
``iloc`` slicing, and ``to_csv``. Pandas is not installed as a dependency:

.. code-block:: python

   descriptor = downloads.stream_dataframe(
       dataframe,
       filename="report.csv",
       chunk_rows=10_000,
   )

Rows are serialized in slices to avoid creating one complete CSV string.
``chunk_rows`` must be positive. The CSV uses UTF-8 text and ``\\n`` line endings.
An empty DataFrame is serialized with its normal column header.

Custom providers
----------------

Implement :class:`dash_downloader.providers.base.StorageProvider`, register the
instance, and use its registered name when creating a descriptor:

.. code-block:: python

   downloads.register_provider(my_provider)
   descriptor = downloads.stream_from_provider(
       my_provider.name,
       source,
       filename="report.bin",
       size_bytes=known_size,
   )

The provider name is included in signed ticket claims. Each worker serving the
ticket must register a compatible provider with access to the same source.

Presigned URLs
--------------

If an object store or another trusted service has already created a presigned
HTTP(S) URL, use :func:`dash_downloader.signed_url_download`:

.. code-block:: python

   from dash_downloader import signed_url_download

   descriptor = signed_url_download(
       presigned_url,
       filename="archive.zip",
       size_bytes=archive_size,
   )

This selects native browser mode and bypasses the Flask/ASGI download endpoint.
The browser connects directly to the URL's origin; configure that origin's CORS
and the application's Content Security Policy as described in
:doc:`security`.

To generate an S3 URL with boto3, see :func:`dash_downloader.providers.s3.create_presigned_url`.
