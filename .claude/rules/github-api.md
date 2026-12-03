# GitHub, OSV and PyPI usage
- All HTTP through `GitHubClient` / `OsvClient` / `PyPIClient`; never call `httpx` directly from flows.
- Facts about these APIs come only from `docs/external-apis.md` or recorded fixtures. If a field is not documented there, record a real response or ask. Do not guess field names.
- Every response field access is optional-safe (pydantic defaults). Unknown fields ignored.
- Handle pagination via `Link` header, honour rate limits (`x-ratelimit-remaining`/`reset`), retry only idempotent GETs with bounded backoff.
- Write methods are blocked in dry-run at the client layer AND checked in flows.
- Token only from env; never log headers.
