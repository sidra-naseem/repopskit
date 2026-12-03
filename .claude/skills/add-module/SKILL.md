---
name: add-module
description: Scaffold a new RepOpsKit module (package, flow, CLI command, tests) consistently.
---
For module `<name>`:
1. Create `src/repopskit/<name>/__init__.py` with a one-line docstring and `flow.py` exposing `plan(settings, client, store, clock) -> list[Action]` (pure planning) and `apply(...)` (executes only when `settings.mode == "apply"`).
2. Add a Typer sub-app in `cli.py` with `plan` (always dry) and `apply` commands.
3. Write actions through `AuditLog`.
4. Create `tests/<name>/` with unit tests, a dry-run flow test using `FixtureClient`, and a CLI test.
5. Add a reusable workflow `.github/workflows/<name>.yml` with `on: workflow_call` only if the phase plan asks for it.
