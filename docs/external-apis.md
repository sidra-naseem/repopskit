# External API facts (verified list; do not extend from memory)

Anything not here must be fetched as a real response into `tests/fixtures/` or marked `TODO(verify)`.

## GitHub REST
- Base `https://api.github.com`. Headers: `Accept: application/vnd.github+json`, `X-GitHub-Api-Version: 2022-11-28`, `Authorization: Bearer <token>`.
- Workflow runs: `GET /repos/{owner}/{repo}/actions/runs` (response key `workflow_runs`; per-run fields used: `id, name, head_sha, run_attempt, event, status, conclusion, created_at, run_started_at, updated_at`).
- Jobs: `GET /repos/{owner}/{repo}/actions/runs/{run_id}/jobs` (key `jobs`; fields `id, name, status, conclusion, started_at, completed_at`).
- Run logs: `GET /repos/{owner}/{repo}/actions/runs/{run_id}/logs` (redirects to a zip archive).
- Pull requests: `GET /repos/{owner}/{repo}/pulls?state=all` · reviews: `GET /repos/{owner}/{repo}/pulls/{number}/reviews`.
- Pagination via `Link` header (`rel="next"`) and `per_page` (max 100). Rate limit headers: `x-ratelimit-remaining`, `x-ratelimit-reset`.
- Webhook signature header: `X-Hub-Signature-256` = `sha256=` + HMAC-SHA256 hex of raw body.
- Reusable workflows are called with `on: workflow_call` and `uses: owner/repo/.github/workflows/file.yml@ref`.
- Verified from recordings in `tests/fixtures/github/` (real repo, `_meta.json` holds paths and rate-limit headers):
  - Runs list is an object `{total_count, workflow_runs[]}`; run also has `head_branch, run_number, workflow_id, actor`. `conclusion` is null while running. Jobs: `{total_count, jobs[]}`; job has `run_id, run_attempt, created_at, steps[]` (step: `name, status, conclusion, number, started_at, completed_at`).
  - PR list is a bare array. PR fields: `id, number, title, state, draft, user, head{ref,sha}, base, created_at, updated_at, closed_at, merged_at, merge_commit_sha, requested_reviewers`. These appear ONLY in `GET /pulls/{n}` (not the list): `merged, merged_by, additions, deletions, changed_files, commits, comments, review_comments, mergeable, mergeable_state, rebaseable, maintainer_can_modify`. Changed file paths need a separate files endpoint (not recorded; TODO(verify) before use).
  - Review fields: `id, user, state (e.g. COMMENTED), submitted_at, commit_id, body, author_association`. Ids exceed 2^31 (use Python int).
  - Rate-limit headers on every response: `x-ratelimit-limit/remaining/reset/used/resource`. `Link` header present only when more pages exist (`rel="next"`, `rel="last"`).

## OSV.dev
- `POST https://api.osv.dev/v1/query` body `{"package":{"name":"<name>","ecosystem":"PyPI"},"version":"<ver>"}` → `{"vulns":[...]}` (empty object if none).
- `POST https://api.osv.dev/v1/querybatch` body `{"queries":[{...same shape...}]}` → results list with vuln ids only; fetch details with `GET https://api.osv.dev/v1/vulns/{id}`.
- Advisory fields used: `id, aliases, summary, details, published, modified, withdrawn, severity, affected[].package, affected[].ranges[].events (introduced/fixed), affected[].versions`. Some fields can be absent; every access must be optional.

## PyPI
- `GET https://pypi.org/pypi/{name}/json` → `info.version` (latest), `releases` (version → files with `upload_time_iso_8601`), `info.yanked` flags per file. Skip yanked and pre-releases when choosing the target.

## Anthropic API
- Python SDK `anthropic`; `client.messages.create(model=..., max_tokens=..., system=..., messages=[...])`; text is in `response.content[i].text` for text blocks; usage in `response.usage.input_tokens/output_tokens`. Model name comes from config; confirm the current id in Anthropic docs before changing it. Price per token is a config value, not hard-coded from memory.

## Conventional Commits 1.0.0
`<type>[optional scope][!]: <description>`, optional body, optional footers; `BREAKING CHANGE:` footer or `!` marks breaking. Types used here: feat, fix, perf, refactor, docs, test, build, ci, chore, revert.
