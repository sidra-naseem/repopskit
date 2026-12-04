"""OSV.dev client behind an interface (docs/external-apis.md §OSV.dev). Reads only."""

import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

import httpx
from pydantic import ValidationError

from repopskit.cve.matching import is_affected
from repopskit.cve.models import Advisory
from repopskit.errors import OsvError

__all__ = ["Advisory", "FixtureOsvClient", "HttpOsvClient", "OsvClient"]


class OsvClient(Protocol):
    def query_batch(self, queries: list[tuple[str, str]]) -> list[list[str]]:
        """For each (package, version) return advisory ids, in order."""
        ...

    def get_vuln(self, vuln_id: str) -> Advisory | None:
        """Return the full advisory, or None if unknown."""
        ...


def _parse(data: object, what: str) -> Advisory:
    try:
        return Advisory.model_validate(data)
    except ValidationError as e:
        raise OsvError(f"unusable advisory body for {what}") from e


class FixtureOsvClient:
    """Reads full `GET /v1/vulns/{id}` responses saved as JSON files in a directory.

    `query_batch` answers by matching the recorded advisories, so it only knows what was recorded.
    """

    def __init__(self, directory: Path) -> None:
        self._dir = directory
        self._cache: list[Advisory] | None = None

    def _all(self) -> list[Advisory]:
        if self._cache is None:
            out: list[Advisory] = []
            for p in sorted(self._dir.glob("*.json")):
                try:
                    data = json.loads(p.read_text("utf-8"))
                except (OSError, ValueError) as e:
                    raise OsvError(f"unreadable fixture {p.name}") from e
                if isinstance(data, dict) and "id" in data and "affected" in data:
                    out.append(_parse(data, p.name))
            self._cache = out
        return self._cache

    def query_batch(self, queries: list[tuple[str, str]]) -> list[list[str]]:
        return [[a.id for a in self._all() if is_affected(a, n, v)] for n, v in queries]

    def get_vuln(self, vuln_id: str) -> Advisory | None:
        return next((a for a in self._all() if a.id == vuln_id), None)


class HttpOsvClient:
    """Live client. Idempotent lookups only; bounded retry on 429/5xx/transport errors.

    The querybatch POST is an idempotent read, so retrying it is safe.
    TODO(verify): querybatch `next_page_token` pagination is not documented in
    docs/external-apis.md, so it is not followed.
    """

    def __init__(
        self,
        base_url: str = "https://api.osv.dev",
        max_retries: int = 3,
        sleep: Callable[[float], None] = time.sleep,
        timeout: float = 20.0,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._max_retries = max_retries
        self._sleep = sleep
        self._timeout = timeout

    def _request(self, method: str, path: str, body: Any = None) -> httpx.Response | None:
        url = f"{self._base}{path}"
        last = "no attempt"
        for attempt in range(self._max_retries + 1):
            if attempt:
                self._sleep(min(2.0 ** (attempt - 1), 8.0))
            try:
                r = httpx.request(
                    method, url, json=body, timeout=self._timeout,
                    headers={"User-Agent": "repopskit"},
                )  # fmt: skip
            except httpx.TransportError as e:
                last = type(e).__name__
                continue
            if r.status_code == 404:
                return None
            if r.status_code == 429 or r.status_code >= 500:
                last = f"HTTP {r.status_code}"
                continue
            if r.status_code != 200:
                raise OsvError(f"OSV returned HTTP {r.status_code} for {path}")
            return r
        raise OsvError(f"OSV request {path} failed after retries: {last}")

    def query_batch(self, queries: list[tuple[str, str]]) -> list[list[str]]:
        if not queries:
            return []
        body = {
            "queries": [
                {"package": {"name": n, "ecosystem": "PyPI"}, "version": v} for n, v in queries
            ]
        }
        r = self._request("POST", "/v1/querybatch", body)
        try:
            results = r.json().get("results") if r else None
        except (ValueError, AttributeError) as e:
            raise OsvError("OSV returned invalid JSON for querybatch") from e
        if not isinstance(results, list) or len(results) != len(queries):
            raise OsvError("OSV querybatch result count does not match the queries")
        return [
            [str(v["id"]) for v in (res.get("vulns") or []) if isinstance(v, dict) and "id" in v]
            if isinstance(res, dict)
            else []
            for res in results
        ]

    def get_vuln(self, vuln_id: str) -> Advisory | None:
        r = self._request("GET", f"/v1/vulns/{vuln_id}")
        if r is None:
            return None
        try:
            return _parse(r.json(), vuln_id)
        except ValueError as e:
            raise OsvError(f"OSV returned invalid JSON for {vuln_id}") from e
