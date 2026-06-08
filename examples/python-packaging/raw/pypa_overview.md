# Python Packaging User Guide — Overview

Source: https://packaging.python.org/en/latest/ (public domain / CC-BY 4.0)

## What is a Python package?

A Python package is a directory containing a `__init__.py` file (or an implicit
namespace package without one) that groups related modules together. Packages are
the unit of distribution: you publish a package to PyPI and users install it with
`pip install <name>`.

## The modern configuration file: pyproject.toml

Since PEP 517 and PEP 518, all project metadata lives in `pyproject.toml`:

```toml
[build-system]
requires = ["setuptools>=68", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "my-package"
version = "1.0.0"
description = "A short description"
requires-python = ">=3.11"
dependencies = ["requests>=2.28"]

[project.urls]
Homepage = "https://example.com"
```

The `[build-system]` table declares the build backend. `[project]` is the
canonical metadata that PyPI, pip, and other tools read.

## Virtual environments

Always develop inside a virtual environment so project dependencies do not
pollute the system Python:

```bash
python -m venv .venv
source .venv/bin/activate   # Linux / macOS
.venv\Scripts\activate      # Windows
```

Each virtual environment has its own `site-packages`, so different projects
can pin conflicting versions of the same library.

## Building a distribution

Install the `build` front-end and run it from the project root:

```bash
pip install build
python -m build
```

This creates two files under `dist/`:

- `my_package-1.0.0.tar.gz` — the source distribution (sdist)
- `my_package-1.0.0-py3-none-any.whl` — the wheel (binary distribution)

## Publishing to PyPI

Use `twine` to upload the built distributions:

```bash
pip install twine
twine upload dist/*
```

`twine` will prompt for your PyPI username and password (or an API token,
which is strongly recommended for security).

## Dependency management with pip

`pip install <package>` fetches from PyPI. A `requirements.txt` file pins
exact versions for reproducible environments:

```
requests==2.31.0
pydantic==2.7.0
```

Generate one from the current environment with `pip freeze > requirements.txt`.
Install it with `pip install -r requirements.txt`.
