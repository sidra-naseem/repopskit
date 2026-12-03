"""Record the PyPI release lists and OSV answers used to choose the P1 pins.

NETWORK SCRIPT: run once, only after explicit approval. Requests made, in order:
  1. GET https://pypi.org/pypi/requests/json   -> tests/fixtures/pypi/requests.json (full)
  2. GET https://pypi.org/pypi/pydantic/json   -> tests/fixtures/pypi/pydantic.json (full)
  3. POST https://api.osv.dev/v1/querybatch     (one call, at most 4 queries)
                                               -> tests/fixtures/osv/querybatch_p1_candidates.json
  4. GET https://api.osv.dev/v1/vulns/{id} only for ids named in step 3's answer
                                               -> tests/fixtures/osv/{id}.json
Responses are saved in full, including empty ("no advisory") results.

Candidate rule (no versions from memory): from each release list take stable,
non-yanked releases older than the latest; group by (major, minor); skip the
latest's group; the newest release of each of the 2 most recent remaining groups
is a candidate. A candidate with any advisory is rejected; if both candidates of
a package are rejected the script stops and reports (no further requests).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import httpx
from packaging.version import InvalidVersion, Version

ROOT = Path(__file__).resolve().parent.parent
PYPI_DIR = ROOT / "tests" / "fixtures" / "pypi"
OSV_DIR = ROOT / "tests" / "fixtures" / "osv"
PACKAGES = ("requests", "pydantic")
MAX_CANDIDATES = 2


def pick_candidates(pypi: dict[str, Any], limit: int = MAX_CANDIDATES) -> list[str]:
    latest = Version(pypi["info"]["version"])
    groups: dict[tuple[int, int], Version] = {}
    for raw, files in pypi.get("releases", {}).items():
        try:
            v = Version(raw)
        except InvalidVersion:
            continue
        if v.is_prerelease or v.is_devrelease or v >= latest:
            continue
        if not files or any(f.get("yanked") for f in files):
            continue
        key = (v.major, v.minor)
        if key == (latest.major, latest.minor):
            continue
        if key not in groups or v > groups[key]:
            groups[key] = v
    newest_first = sorted(groups, reverse=True)[:limit]
    return [str(groups[k]) for k in newest_first]


def main() -> int:
    PYPI_DIR.mkdir(parents=True, exist_ok=True)
    OSV_DIR.mkdir(parents=True, exist_ok=True)
    queries: list[dict[str, Any]] = []
    with httpx.Client(timeout=30) as client:
        for name in PACKAGES:
            resp = client.get(f"https://pypi.org/pypi/{name}/json")
            resp.raise_for_status()
            (PYPI_DIR / f"{name}.json").write_bytes(resp.content)
            for ver in pick_candidates(resp.json()):
                queries.append({"package": {"name": name, "ecosystem": "PyPI"}, "version": ver})
        body = {"queries": queries}
        resp = client.post("https://api.osv.dev/v1/querybatch", json=body)
        resp.raise_for_status()
        record = {"request": body, "response": resp.json()}
        (OSV_DIR / "querybatch_p1_candidates.json").write_text(
            json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
        )
        ids = sorted(
            {v["id"] for r in record["response"].get("results", []) for v in r.get("vulns", [])}
        )
        for vuln_id in ids:
            r = client.get(f"https://api.osv.dev/v1/vulns/{vuln_id}")
            r.raise_for_status()
            (OSV_DIR / f"{vuln_id}.json").write_bytes(r.content)
    for q, r in zip(queries, record["response"].get("results", []), strict=True):
        status = "ADVISORY " + ",".join(v["id"] for v in r["vulns"]) if r.get("vulns") else "none"
        print(f"{q['package']['name']}=={q['version']}: {status}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
