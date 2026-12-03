# OSV captures
`GHSA-v9pg-7xvm-68hf.json` (python-multipart 0.0.30, P2) and `GHSA-cpwx-vrp4-4pq7.json` (jinja2 3.1.5, P3): full responses from `GET https://api.osv.dev/v1/vulns/{id}`, captured 2026-12-03. Pins confirmed with `POST /v1/query` (python-multipart 0.0.30 matches one advisory; jinja2 3.1.5 matches one advisory). Not edited.
`tests/fixtures/pypi/ordertrack_planted_pins.json` and `ordertrack_pytest_randomly.json` hold the PyPI facts (latest, pinned exists, not yanked) for the planted pins; reduced from full responses by a script.
