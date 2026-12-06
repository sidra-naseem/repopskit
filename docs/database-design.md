# Database design

SQLite via SQLAlchemy 2.0 (typed `Mapped[]`). Timestamps are timezone-aware UTC, stored as ISO-8601 text via a custom type. Migrations: none (create_all) until an ADR says otherwise.

## A. OrderTrack DB (`examples/ordertrack`)
### `orders`
| Column | Type | Constraints |
|---|---|---|
| id | INTEGER | PK autoincrement |
| customer_email | TEXT | NOT NULL |
| sku | TEXT | NOT NULL |
| quantity | INTEGER | NOT NULL, CHECK ≥ 1 |
| unit_price_cents | INTEGER | NOT NULL, CHECK ≥ 0 |
| total_cents | INTEGER | NOT NULL |
| status | TEXT | NOT NULL, one of created/paid/shipped/delivered/cancelled, default created |
| created_at | DATETIME | NOT NULL |
| updated_at | DATETIME | NOT NULL |
Index: `ix_orders_status(status)`.
### `order_status_history`
`id` PK · `order_id` FK→orders.id NOT NULL · `from_status` TEXT NULL (null for creation) · `to_status` TEXT NOT NULL · `changed_at` DATETIME NOT NULL. Index on `order_id`.

## B. RepOpsKit DB (`out/repopskit.db`, path from config)
Natural GitHub ids are used as primary keys where stable. All writes are upserts keyed on those ids.

| Table | Columns (PK first) | Notes |
|---|---|---|
| repos | id, full_name UNIQUE | |
| workflow_runs | id (GitHub run id), repo_id FK, workflow_name, head_sha, head_branch, run_attempt, event, status, conclusion, created_at, run_started_at, updated_at | queue time = run_started_at − created_at |
| jobs | id, run_id FK, name, status, conclusion, started_at, completed_at | duration = completed_at − started_at |
| test_results | id, run_id FK, run_attempt, test_id (nodeid), outcome (passed/failed/skipped), duration_s; UNIQUE(run_id, run_attempt, test_id) | from JUnit XML or fixtures; ingest is an idempotent upsert; commit order = run id (one run per commit) |
| pull_requests | id, repo_id FK, number, title, author, is_bot, state, created_at, first_review_at NULL, merged_at NULL, closed_at NULL, additions, deletions, changed_files, head_sha | |
| reviews | id, pr_id FK, reviewer, state, submitted_at | |
| commits | sha, repo_id FK, message, committed_at, pr_number NULL | conventional parse is computed, not stored |
| releases | id, repo_id FK, tag, created_at, source ('fixture'/'github') | deployment proxy for DORA |
| dependency_updates | id, repo_id, package, current, target, bump, risk_score, decision, created_at | |
| advisories | id (OSV id), summary, severity NULL, published_at, fixed_versions JSON | |
| vuln_findings | id, repo_id, advisory_id FK, package, pinned_version, reachability, detected_at, fixed_at NULL, fix_pr NULL | MTTR = fixed_at − detected_at |
| findings | id, kind, key, severity, evidence JSON, proposed_fix, created_at, issue_number NULL | UNIQUE(kind,key) |
| actions | id, ts, module, action, target, mode, inputs_hash, outcome, reason | mirrors audit JSONL |
| llm_calls | id, created_at, model, purpose, key (sha256 of model+system+user), cached, input_tokens, output_tokens, cost_usd, status (ok/error/budget_exceeded/invalid_json) | audit row per call incl. cache hits and refusals; budget = sum(cost_usd) this calendar month (ADR-023) |
| llm_cache | key PK, response, created_at | only validated responses are cached |

DORA definitions used (document in `metrics/dora.py` docstrings): Deployment frequency = releases per week. Lead time = merged_at of PR → next release created_at (median). Change failure rate = releases followed by a revert/hotfix release within 7 days ÷ releases (rule documented, configurable). Time to restore = failed-run-on-default-branch → next successful run (median). State these proxies in the README; do not call them official.
