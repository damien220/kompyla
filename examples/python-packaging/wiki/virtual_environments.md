---
title: Virtual Environments
type: concept
sources:
  - raw/pypa_overview.md
created: "2025-01-15"
updated: "2025-01-15"
confidence: 0.92
tags:
  - virtualenv
  - isolation
  - venv
---

# Virtual Environments

## Summary

A virtual environment is an isolated Python installation that has its own
`site-packages` directory, independent of the system Python and every other
virtual environment on the machine. Using one per project ensures dependency
versions cannot conflict, makes the dependency list explicit, and lets you
reproduce the exact environment on another machine.

## Overview

Python ships `venv` in the standard library (Python 3.3+). Third-party tools
such as `virtualenv`, `conda`, and `uv` offer additional features but all
produce the same isolation guarantee.

## Key Points

- Each virtual environment contains its own `python` binary and `pip`.
- Activation modifies `PATH` so the environment's binaries take precedence.
- Deactivating restores the original `PATH`; the environment directory persists.
- Never commit the environment directory (`.venv/`, `venv/`) — add it to
  `.gitignore` and document dependencies in `pyproject.toml` or
  `requirements.txt` instead.

## Creating and Activating

```bash
# Create
python -m venv .venv

# Activate (Linux / macOS)
source .venv/bin/activate

# Activate (Windows PowerShell)
.venv\Scripts\Activate.ps1

# Deactivate (any platform)
deactivate
```

The prompt prefix `(.venv)` confirms the environment is active.

## Installing Packages Inside

```bash
pip install requests pydantic   # install from PyPI
pip install -e .                # install current project in editable mode
pip install -r requirements.txt # install a pinned list
```

All installed packages go into `.venv/lib/pythonX.Y/site-packages/`.

## Reproducing an Environment

```bash
# Save
pip freeze > requirements.txt

# Restore on a new machine
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

For more reproducible builds, consider `pip-tools` (`pip-compile`) or `uv`.

## Related Pages

- [[pyproject.toml]]
- [[pip and Dependencies]]
- [[Publishing to PyPI]]
