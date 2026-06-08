---
title: Publishing to PyPI
type: guide
sources:
  - raw/pypa_overview.md
created: "2025-01-15"
updated: "2025-01-15"
confidence: 0.93
tags:
  - pypi
  - twine
  - distribution
  - publishing
---

# Publishing to PyPI

## Summary

Publishing a Python package makes it installable by anyone with `pip install
<name>`. The process involves building a source distribution (sdist) and a
wheel, then uploading both to the Python Package Index (PyPI) using `twine`.
An API token is strongly preferred over a password for authentication.

## Overview

PyPI is the official public registry at https://pypi.org. TestPyPI
(https://test.pypi.org) is a separate sandbox for trying the upload workflow
without affecting real users — always test there first.

## Steps

### 1 — Prepare `pyproject.toml`

Ensure the following fields are set:

```toml
[project]
name = "my-unique-package-name"
version = "1.0.0"
description = "One-line description"
readme = "README.md"
license = {text = "MIT"}
requires-python = ">=3.11"

[project.urls]
Homepage = "https://github.com/you/repo"
```

### 2 — Create a PyPI account and API token

1. Register at https://pypi.org/account/register/
2. Go to **Account settings → API tokens → Add API token**
3. Scope it to the specific project (after first upload) or to your whole account

Store the token in `~/.pypirc`:

```ini
[pypi]
username = __token__
password = pypi-AgEIcH...your-token...
```

### 3 — Build distributions

```bash
pip install build
python -m build
# Creates dist/my_package-1.0.0.tar.gz and dist/my_package-1.0.0-py3-none-any.whl
```

### 4 — Upload to TestPyPI first

```bash
pip install twine
twine upload --repository testpypi dist/*
pip install --index-url https://test.pypi.org/simple/ my-unique-package-name
```

### 5 — Upload to PyPI

```bash
twine upload dist/*
pip install my-unique-package-name
```

## Versioning

Follow [Semantic Versioning](https://semver.org): `MAJOR.MINOR.PATCH`.
Never re-upload a version — PyPI does not allow overwriting. Bump the version
and build again. The `bump-my-version` or `hatch version` tools automate this.

## Related Pages

- [[pyproject.toml]]
- [[Virtual Environments]]
- [[pip and Dependencies]]
