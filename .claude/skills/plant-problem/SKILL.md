---
name: plant-problem
description: Add or modify a planted problem in OrderTrack and keep ground truth in sync.
---
1. Every planted problem has an ID (P1-P9) in `docs/requirements.md` section 5 and an entry in `examples/ordertrack/planted_problems.json` with: id, kind, location (file/test id), expected_module, expected_detection, how_to_verify.
2. Implement it only inside `scripts/plant_problems.py` (idempotent, with `--revert`). The clean app must stay green without it.
3. Verify package versions and advisories from recorded OSV/PyPI fixtures, not memory.
4. Add a test in `tests/scripts/` proving plant then revert yields identical files (hash compare).
