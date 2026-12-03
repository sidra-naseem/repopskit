# Architecture Decision Records

Format: `ADR-NNN Title — Status — Context — Decision — Consequences`. Add new ADRs at the bottom. Never delete; supersede.

## ADR-001 CLI + reusable workflows first; GitHub App is a stretch — Accepted
Context: Time and usage limits; most value is in the logic. Decision: Ship a Typer CLI and `workflow_call` workflows. Webhook/GitHub App only after Phase 9. Consequence: No app-installation auth code early; token auth only.

## ADR-002 Fixture-driven history because GitHub cannot backdate — Accepted
Context: PR, review and run timestamps are set by GitHub. Decision: Generate API-shaped fixtures with a seed for historical metrics; use real GitHub only for live smoke tests. Consequence: README must state which numbers come from synthetic history.

## ADR-003 Dry-run default and audit trail — Accepted
Decision: `mode: dry-run` default; all actions logged to JSONL and `actions` table. Consequence: Apply mode requires explicit config change.

## ADR-004 Python, SQLite, scikit-learn — Accepted
Decision: Python 3.11+, SQLite (no server), scikit-learn for small interpretable models. Consequence: Easy local demo; not for multi-tenant scale.

## ADR-005 Deterministic logic first, LLM second — Accepted
Decision: Bump, risk score, reachability, triage rules are deterministic. LLM only summarises or classifies leftovers, with JSON validation, caching and a budget cap. Consequence: Tests need no model; behaviour is explainable.

## ADR-006 Reachability is static and conservative — Accepted
Decision: AST import/call scan; result is reachable/unreachable/unknown; unknown is treated as reachable. Consequence: Documented false-positive risk; no false "safe" claims.

## ADR-007 Sample app lives in `examples/ordertrack` — Accepted
Decision: Develop inside the monorepo; publish it to a separate `ordertrack-demo` GitHub repo for live demos. Consequence: `scripts/` can copy it out.

## ADR-008 Audit record carries a deterministic `audit_id` — Accepted
Decision: Besides the 8 fields in architecture.md §Audit, each record has `audit_id` = first 12 hex of sha256(ts, module, action, target, inputs_hash), needed by the PR/issue footer. `inputs_hash` is sha256 of canonical (sorted-key) JSON. Consequence: Same inputs + FixedClock give identical records; only fully identical actions at the same instant share an id. `Action` lives in `models.py` as architecture.md states.
