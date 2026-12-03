---
name: phase-done
description: Close a RepOpsKit phase. Use when deliverables are implemented or when usage limits are near.
---
1. Run `ruff check . && ruff format --check . && mypy src && pytest -q`. Fix failures at the cause.
2. Run the `reviewer` agent once; fix reported defects.
3. Add ADRs for non-obvious decisions to `docs/decisions.md`.
4. Update `docs/progress.md`: status, what was done, next step, open questions.
5. Commit with Conventional Commit messages. Do not push. Print the final summary in 6 lines or fewer.
