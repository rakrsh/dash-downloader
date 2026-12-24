Security
========

Download descriptors grant access to data. Treat them as bearer credentials and
protect them accordingly.

Signing secret
--------------

Use at least 32 bytes of unpredictable secret material. Load it from a secret
manager or environment variable, not from source control:

.. code-block:: python

   config = DownloaderConfig.from_env("DASH_DOWNLOADER_SECRET")

Every application worker that verifies a descriptor must use the same secret.
Rotating the secret immediately invalidates tickets signed with the old value.
Keep the configured ticket lifetime short enough for the application; the default
is 300 seconds.

Ticket properties and limitations
---------------------------------

Tickets contain serialized claims, an expiration time, and a random nonce; the
claims are authenticated using HMAC-SHA256 and compared in constant time. The
payload is **signed, not encrypted**: anyone who obtains a ticket can decode its
claims. Do not put confidential values in provider claims or expose ticket URLs
in public pages, analytics, logs, or referrer-bearing links.

Tickets are bearer credentials. The nonce makes issued tickets distinct; it is
not a one-time-use store and does not prevent replay before expiry. There is no
per-ticket revocation endpoint. Expiration and signing-key rotation are the
available invalidation controls.

Local filesystem boundary
-------------------------

The local provider resolves the configured root and candidate paths, follows
symlinks, and verifies that the resolved file remains beneath the root. It rejects
directories and paths outside the root. Use a dedicated export directory and
avoid allowing untrusted users to modify its symlinks or contents while downloads
are being prepared.

The ``filename`` parameter controls the suggested download name, not the source
path. Response headers sanitize path components and control characters and use
an RFC 5987 UTF-8 filename parameter.

Presigned URLs
--------------

``signed_url_download`` checks that the URL is absolute HTTP(S); it does not
create, inspect, shorten, or revoke that URL. Anyone with the URL can use it
until its own expiry. Use your storage provider's short expiration and least
privilege policies.

The browser fetches streamed descriptors using ``fetch``. A presigned URL in
native mode is triggered as a browser navigation/download. Configure the storage
origin's CORS rules when your app needs cross-origin JavaScript fetches, and add
the origin to the app's Content Security Policy ``connect-src`` when applicable.
Do not accept arbitrary user-provided URLs as trusted descriptors.

Response headers and proxies
----------------------------

The built-in adapters set ``Cache-Control: no-store``,
``X-Content-Type-Options: nosniff``, an attachment ``Content-Disposition``, and
``X-Accel-Buffering: no``. These headers reduce caching, content sniffing, and
proxy buffering risks but do not replace authentication for descriptor creation
or controls on the source data.

The endpoint intentionally has no built-in authentication session check: holding
a valid ticket is the authorization mechanism. Ensure only authorized callbacks
can create descriptors for protected data.
