Installation
============

Requirements
------------

* Python 3.10 or newer (below Python 4).
* Dash 2.17 or newer (installed as a package dependency).
* A supported browser with the Fetch and Streams APIs for progress-reporting
  downloads. Native mode uses an ordinary browser download.

Install from PyPI
-----------------

.. code-block:: console

   python -m pip install dash-downloader

The package installs its Dash component JavaScript bundle alongside the Python
module. No frontend build is required by applications using the published package.

Optional S3 helper
------------------

The S3 helper creates a presigned ``GetObject`` URL. Install the extra to use the
default boto3 client:

.. code-block:: console

   python -m pip install "dash-downloader[s3]"

You can instead supply a compatible client explicitly, which is useful when
injecting an already configured boto3 client.

Development and documentation dependencies
-------------------------------------------

This repository uses ``uv`` dependency groups. Install the docs group with:

.. code-block:: console

   uv sync --group docs

Install the development and documentation groups together when running tests and
building the docs:

.. code-block:: console

   uv sync --group dev --group docs

Build the single-version HTML site with:

.. code-block:: console

   uv run --group docs sphinx-build -b html -W --keep-going docs docs/_build/html

The ``-W`` option treats documentation warnings as errors, and ``--keep-going``
reports multiple issues in a single build.

Install a local checkout
------------------------

For iterative development, use an editable install and build the frontend bundle
after changing the TypeScript component:

.. code-block:: console

   uv sync --group dev --group docs
   npm ci
   npm run build

The generated bundle is written to
``src/dash_downloader/dash_downloader.min.js`` and is included in Python
distributions.
