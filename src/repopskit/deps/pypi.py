"""PyPI JSON API client behind an interface (docs/external-apis.md §PyPI)."""

import json
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

import httpx
from pydantic import BaseModel

from repopskit.deps.parser import normalize_name
from repopskit.deps.versions import ReleaseInfo
from repopskit.errors import PyPIError


class PackageInfo(BaseModel):
    name: str
    latest: str = ""
    releases: list[ReleaseInfo] = []


class PyPIClient(Protocol):
    def get_package(self, name: str) -> PackageInfo | None:
        """Return release data, or None if the package is unknown."""
        ...


def _ts(s: object) -> datetime | None:
    if not isinstance(s, str):
        return None
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return None


def parse_package(name: str, data: dict[str, Any]) -> PackageInfo:
    """Releases without files are skipped; a version is yanked only if all its files are."""
    info = data.get("info") or {}
    releases: list[ReleaseInfo] = []
    for version, files in (data.get("releases") or {}).items():
        if not isinstance(files, list) or not files:
            continue
        times = [t for t in (_ts(f.get("upload_time_iso_8601")) for f in files) if t]
        releases.append(
            ReleaseInfo(
                version=version,
                uploaded=min(times) if times else None,
                yanked=all(bool(f.get("yanked")) for f in files),
            )
        )
    return PackageInfo(name=name, latest=str(info.get("version") or ""), releases=releases)


class FixturePyPIClient:
    """Reads full `GET /pypi/<pkg>/json` responses saved as `<name>.json` in a directory."""

    def __init__(self, directory: Path) -> None:
        self._dir = directory

    def get_package(self, name: str) -> PackageInfo | None:
        path = self._dir / f"{normalize_name(name)}.json"
        if not path.is_file():
            return None
        try:
            data = json.loads(path.read_text("utf-8"))
        except (OSError, ValueError) as e:
            raise PyPIError(f"unreadable fixture {path.name}") from e
        if not isinstance(data, dict) or "releases" not in data:
            return None
        return parse_package(normalize_name(name), data)


class HttpPyPIClient:
    """Live client. GET only; bounded retry on 429/5xx/transport errors."""

    def __init__(
        self,
        base_url: str = "https://pypi.org/pypi",
        max_retries: int = 3,
        sleep: Callable[[float], None] = time.sleep,
        timeout: float = 20.0,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._max_retries = max_retries
        self._sleep = sleep
        self._timeout = timeout

    def get_package(self, name: str) -> PackageInfo | None:
        url = f"{self._base}/{normalize_name(name)}/json"
        last = "no attempt"
        for attempt in range(self._max_retries + 1):
            if attempt:
                self._sleep(min(2.0 ** (attempt - 1), 8.0))
            try:
                r = httpx.get(url, timeout=self._timeout, headers={"User-Agent": "repopskit"})
            except httpx.TransportError as e:
                last = type(e).__name__
                continue
            if r.status_code == 404:
                return None
            if r.status_code == 429 or r.status_code >= 500:
                last = f"HTTP {r.status_code}"
                continue
            if r.status_code != 200:
                raise PyPIError(f"PyPI returned HTTP {r.status_code} for {name}")
            try:
                data = r.json()
            except ValueError as e:
                raise PyPIError(f"PyPI returned invalid JSON for {name}") from e
            if not isinstance(data, dict):
                raise PyPIError(f"PyPI returned unexpected JSON for {name}")
            return parse_package(normalize_name(name), data)
        raise PyPIError(f"PyPI request for {name} failed after retries: {last}")
