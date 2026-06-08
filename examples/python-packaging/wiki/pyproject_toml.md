---
title: pyproject.toml
type: article
sources:
  - raw/pypa_overview.md
created: "2025-01-15"
updated: "2025-01-15"
confidence: 0.95
tags:
  - configuration
  - pep517
  - pep518
  - build-system
---

# pyproject.toml

## Summary

`pyproject.toml` is the canonical, PEP-517/518-mandated configuration file for
Python projects. It replaces the older `setup.py` / `setup.cfg` pattern and
stores build-system requirements, project metadata, and optional tool-specific
settings in a single TOML file. All modern Python tools (pip, build, twine,
pytest, mypy, ruff, etc.) read from this file.

## Overview

Introduced by PEP 518 (2016) and extended by PEP 517, `pyproject.toml` defines
two mandatory concerns:

1. **`[build-system]`** — which backend to use to produce a distribution
2. **`[project]`** — package name, version, description, and dependencies

A minimal file looks like this:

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
```

## Key Fields

| Field | Required | Description |
|---|---|---|
| `name` | Yes | Normalised package name (letters, numbers, `-`, `_`, `.`) |
| `version` | Yes* | Semantic version string (*or use `dynamic = ["version"]`) |
| `description` | No | One-line summary shown on PyPI |
| `requires-python` | Recommended | Minimum Python version, e.g. `">=3.11"` |
| `dependencies` | No | Runtime dependencies with optional version specifiers |
| `optional-dependencies` | No | Groups of extras, e.g. `[project.optional-dependencies] dev = [...]` |

## Optional Sections

```toml
[project.urls]
Homepage = "https://example.com"
Repository = "https://github.com/org/repo"

[project.scripts]
my-tool = "my_package.cli:main"

[tool.setuptools.packages.find]
where = ["."]
```

`[project.scripts]` creates console entry points. `[tool.*]` tables are
reserved for tools (pytest, mypy, ruff, etc.) to store their own config.

## Dynamic Metadata

```toml
[project]
dynamic = ["version"]

[tool.setuptools.dynamic]
version = {attr = "my_package.__version__"}
```

Lets the build backend compute metadata at build time instead of hardcoding it.

## Related Pages

- [[Virtual Environments]]
- [[Publishing to PyPI]]
- [[pip and Dependencies]]
