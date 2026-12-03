---
paths:
  - "src/**/*.py"
  - "scripts/**/*.py"
  - "examples/**/*.py"
---
# Python style
- Python 3.11+, full type hints, mypy strict clean. Use `from __future__ import annotations` not required.
- Pydantic v2 models for all data crossing a boundary. `model_config = ConfigDict(extra="ignore")` for external payloads, `extra="forbid"` for config.
- Pure functions for logic; no I/O inside scoring, parsing or metric functions.
- No `datetime.now()`/`time.time()` outside `clock.py`. Inject `Clock`.
- No bare `except`; catch specific errors; raise typed errors from `repopskit.errors`.
- No global mutable state. No `print` in library code; CLI output via Typer `echo`; diagnostics via `logging`.
- Functions ≤ 40 lines where practical; modules have a one-line docstring stating purpose. Docstrings explain *why* and units (seconds vs minutes).
- Imports sorted by ruff. No wildcard imports. No new dependency without an ADR.
