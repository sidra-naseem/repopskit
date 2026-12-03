# PyPI captures
All files here come from `GET https://pypi.org/pypi/<pkg>/json`. **All are trimmed**: the full responses (about 9 MB) were reduced by a script and the raw JSON was not kept. The exceptions are `requests.json` and `pydantic.json` below, which are full responses.

| File | Captured | Fields kept |
|---|---|---|
| `ordertrack_clean_pins.json` | 2026-12-03 | per package: `info.version` as `latest`, `info.requires_python` (packages: fastapi, uvicorn, SQLAlchemy, pydantic, email-validator, Jinja2, python-multipart, starlette, httpx, pytest) |
| `ordertrack_planted_pins.json` | 2026-12-03 | per package: `latest` (`info.version`), `pinned`, `pinned_exists` (pinned key present in `releases`), `pinned_yanked` (any file yanked), `pinned_upload_time` (first file's `upload_time_iso_8601`) (requests, pydantic, jinja2, python-multipart) |
| `ordertrack_pytest_randomly.json` | 2026-12-03 | `info.version` as `latest`, `info.requires_python` |

| `requests.json`, `pydantic.json` | 2026-12-03 | none trimmed: full `GET /pypi/<pkg>/json` responses (release lists used to pick the P1 candidates) |

In `ordertrack_planted_pins.json` the requests and pydantic entries were rebuilt from those full files; jinja2 and python-multipart entries are from the first capture.

Each reduced file is a derived summary, not a raw capture.
