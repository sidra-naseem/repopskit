"""Apply or revert the planted problems P1-P5 in examples/ordertrack.

    python scripts/plant_problems.py            # apply (idempotent)
    python scripts/plant_problems.py --revert   # back to the clean app
    python scripts/plant_problems.py --status
    python scripts/plant_problems.py --dry-run  # show what would change

Only local files in the target directory are touched. A file whose current
content is neither the known clean nor the known planted text is never
overwritten (exit code 2) unless --force is given.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import planted_truth  # noqa: E402

DEFAULT_TARGET = Path(__file__).resolve().parent.parent / "examples" / "ordertrack"

CLEAN_REQUIREMENTS = """\
fastapi==0.165.0
uvicorn==0.55.0
SQLAlchemy==2.0.50
pydantic==2.14.4
email-validator==2.4.0
Jinja2==3.1.6
python-multipart==0.0.34
"""

# P1: pydantic, jinja2 and requests are behind the latest release.
# P2: python-multipart 0.0.30 has GHSA-v9pg-7xvm-68hf; app/forms.py calls parse_form.
# P3: jinja2 3.1.5 has GHSA-cpwx-vrp4-4pq7; the sandbox is never used.
PLANTED_REQUIREMENTS = """\
fastapi==0.165.0
uvicorn==0.55.0
SQLAlchemy==2.0.50
pydantic==2.9.2
email-validator==2.4.0
Jinja2==3.1.5
python-multipart==0.0.30
requests==2.33.0
"""

CLEAN_REQUIREMENTS_DEV = """\
-r requirements.txt
pytest==8.4.2
httpx==0.29.0
"""

PLANTED_REQUIREMENTS_DEV = """\
-r requirements.txt
pytest==8.4.2
pytest-randomly==5.1.0
httpx==0.29.0
"""

CLEAN_CI = """\
name: ci
on:
  push:
    branches: [main]
  pull_request:
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: pip
          cache-dependency-path: |
            requirements.txt
            requirements-dev.txt
      - run: pip install -r requirements-dev.txt
      - run: pytest -q
"""

PLANTED_CI = """\
name: ci
on:
  push:
    branches: [main]
  pull_request:
jobs:
  install:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -r requirements-dev.txt
  test:
    needs: install
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -r requirements-dev.txt
      - run: pytest -q
  package:
    needs: test
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: tar czf ordertrack.tgz app requirements.txt
"""

FORMS_PY = '''\
"""Helpers for reading form bodies outside the framework."""

from typing import Any

from python_multipart import parse_form


def read_form_body(headers: dict[str, bytes], stream: Any) -> dict[str, str]:
    fields: dict[str, str] = {}

    def on_field(field: Any) -> None:
        name = (field.field_name or b"").decode()
        fields[name] = (field.value or b"").decode()

    parse_form(headers, stream, on_field, None)
    return fields
'''

REGRESSIONS_PY = """\
import random
import time
from datetime import datetime

from fastapi.testclient import TestClient

from app.main import create_app
from app.service import system_clock

PAYLOAD = {
    "customer_email": "a@example.com",
    "sku": "ABC-1",
    "quantity": 1,
    "unit_price_cents": 100,
}

shared = TestClient(create_app("sqlite://"))


def test_orders_start_empty() -> None:
    assert shared.get("/orders").json() == []


def test_create_order_persists() -> None:
    assert shared.post("/orders", json=PAYLOAD).status_code == 201
    assert len(shared.get("/orders").json()) >= 1


def test_updated_at_same_second_after_status_change() -> None:
    client = TestClient(create_app("sqlite://", clock=system_clock))
    created = client.post("/orders", json=PAYLOAD).json()
    time.sleep(0.25)
    updated = client.patch(f"/orders/{created['id']}/status", json={"status": "paid"}).json()
    first = datetime.fromisoformat(created["created_at"])
    second = datetime.fromisoformat(updated["updated_at"])
    assert first.second == second.second


def test_status_names_listed_in_order() -> None:
    names = list({"paid", "shipped"})
    assert names == ["paid", "shipped"]


def test_upstream_latency_within_budget() -> None:
    latency_ms = random.random() * 100
    assert latency_ms >= 25, "upstream timeout"
"""

FORMS_TEST_PY = """\
import io

from app.forms import read_form_body


def test_read_form_body_urlencoded() -> None:
    body = b"status=paid&note=ok"
    headers = {
        "Content-Type": b"application/x-www-form-urlencoded",
        "Content-Length": str(len(body)).encode(),
    }
    assert read_form_body(headers, io.BytesIO(body)) == {"status": "paid", "note": "ok"}
"""

BULK_PY = """\
import time
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def seeded_orders(make_order: Callable[..., dict[str, object]]) -> None:
    time.sleep(1.5)
    for i in range(5):
        make_order(sku=f"BULK-{i}")


def test_bulk_list_all(client: TestClient, seeded_orders: None) -> None:
    assert len(client.get("/orders").json()) == 5


def test_bulk_filter_created(client: TestClient, seeded_orders: None) -> None:
    assert len(client.get("/orders?status=created").json()) == 5


def test_bulk_pagination(client: TestClient, seeded_orders: None) -> None:
    assert [o["id"] for o in client.get("/orders?limit=2&offset=3").json()] == [4, 5]
"""


@dataclass(frozen=True)
class Item:
    path: str
    clean: str | None  # None: file does not exist in the clean app
    planted: str


ITEMS = [
    Item("requirements.txt", CLEAN_REQUIREMENTS, PLANTED_REQUIREMENTS),
    Item("requirements-dev.txt", CLEAN_REQUIREMENTS_DEV, PLANTED_REQUIREMENTS_DEV),
    Item(".github/workflows/ci.yml", CLEAN_CI, PLANTED_CI),
    Item("app/forms.py", None, FORMS_PY),
    Item("tests/test_forms.py", None, FORMS_TEST_PY),
    Item("tests/test_regressions.py", None, REGRESSIONS_PY),
    Item("tests/test_orders_bulk.py", None, BULK_PY),
]

REG = "tests/test_regressions.py"
FIXTURES = "tests/fixtures"  # repo-level fixtures that back the ground truth

GROUND_TRUTH: list[dict[str, Any]] = [
    {
        "id": "P1",
        "title": "Outdated pinned dependencies",
        "module": "dependency",
        "kind": "outdated",
        "files": ["requirements.txt"],
        "details": {
            "packages": [
                {"name": "requests", "pinned": "2.33.0", "latest_at_build": "2.34.2"},
                {"name": "pydantic", "pinned": "2.9.2", "latest_at_build": "2.14.4"},
                {"name": "jinja2", "pinned": "3.1.5", "latest_at_build": "3.1.6"},
            ],
            "source": f"{FIXTURES}/pypi/ordertrack_planted_pins.json",
        },
    },
    {
        "id": "P2",
        "title": "Reachable vulnerable dependency",
        "module": "cve",
        "kind": "vulnerable_reachable",
        "files": ["requirements.txt", "app/forms.py"],
        "details": {
            "package": "python-multipart",
            "pinned": "0.0.30",
            "advisory": "GHSA-v9pg-7xvm-68hf",
            "aliases": ["CVE-2026-53540", "PYSEC-2026-3040"],
            "fixed": "0.0.31",
            "vulnerable_symbol": "python_multipart.parse_form",
            "used_in": "app/forms.py",
            "expected_reachability": "reachable",
            "source": f"{FIXTURES}/osv/GHSA-v9pg-7xvm-68hf.json",
        },
    },
    {
        "id": "P3",
        "title": "Unreachable vulnerable dependency",
        "module": "cve",
        "kind": "vulnerable_unreachable",
        "files": ["requirements.txt"],
        "details": {
            "package": "jinja2",
            "pinned": "3.1.5",
            "advisory": "GHSA-cpwx-vrp4-4pq7",
            "aliases": ["CVE-2025-27516", "PYSEC-2026-1471"],
            "fixed": "3.1.6",
            "vulnerable_symbol": "jinja2.sandbox.SandboxedEnvironment",
            "used_in": None,
            "expected_reachability": "unreachable",
            "note": "jinja2 is also outdated (P1); the sandbox is imported nowhere.",
            "source": f"{FIXTURES}/osv/GHSA-cpwx-vrp4-4pq7.json",
        },
    },
    {
        "id": "P4",
        "title": "Four flaky tests",
        "module": "flaky",
        "kind": "flaky_tests",
        "files": ["tests/test_regressions.py", "requirements-dev.txt"],
        "details": {
            "tests": [
                {
                    "id": f"{REG}::test_updated_at_same_second_after_status_change",
                    "cause": "time",
                    "approx_failure_rate": 0.25,
                },
                {
                    "id": f"{REG}::test_status_names_listed_in_order",
                    "cause": "ordering",
                    "approx_failure_rate": 0.5,
                },
                {
                    "id": f"{REG}::test_orders_start_empty",
                    "cause": "shared_state",
                    "approx_failure_rate": 0.5,
                    "note": "fails when test_create_order_persists runs first (shuffled order)",
                },
                {
                    "id": f"{REG}::test_upstream_latency_within_budget",
                    "cause": "random",
                    "approx_failure_rate": 0.25,
                },
            ],
            "healthy_suite_excludes": ["tests/test_regressions.py"],
        },
    },
    {
        "id": "P5",
        "title": "Slow CI",
        "module": "bottleneck",
        "kind": "slow_ci",
        "files": [".github/workflows/ci.yml", "tests/test_orders_bulk.py"],
        "details": {
            "findings": ["no_pip_cache", "serial_jobs", "time_sleep_in_fixture"],
            "sleep_seconds_per_test": 1.5,
        },
    },
]
GROUND_TRUTH_IDS = [p["id"] for p in GROUND_TRUTH]


def _read(path: Path) -> str | None:
    if not path.exists():
        return None
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def state(target: Path) -> dict[str, str]:
    """Per path: clean | planted | other."""
    out: dict[str, str] = {}
    for item in ITEMS:
        current = _read(target / item.path)
        if current == item.clean:
            out[item.path] = "clean"
        elif current == item.planted:
            out[item.path] = "planted"
        else:
            out[item.path] = "other"
    return out


def run(target: Path, revert: bool, dry_run: bool = False, force: bool = False) -> int:
    st = state(target)
    blocked = [p for p, s in st.items() if s == "other"]
    if blocked and not force:
        print(f"refusing: unexpected content in {blocked}; use --force to overwrite")
        return 2
    for item in ITEMS:
        path = target / item.path
        want = item.clean if revert else item.planted
        if st[item.path] == ("clean" if revert else "planted") and not blocked:
            continue
        verb = "restore" if revert else "plant"
        if want is None:
            print(f"{'would ' if dry_run else ''}delete {item.path}")
            if not dry_run:
                path.unlink(missing_ok=True)
        else:
            print(f"{'would ' if dry_run else ''}{verb} {item.path}")
            if not dry_run:
                _write(path, want)
    if not dry_run:
        if revert:
            planted_truth.remove(target, GROUND_TRUTH_IDS)
        else:
            planted_truth.merge(target, GROUND_TRUTH)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--target", type=Path, default=DEFAULT_TARGET)
    ap.add_argument("--revert", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args(argv)
    if args.status:
        for p, s in state(args.target).items():
            print(f"{s:8} {p}")
        return 0
    return run(args.target, args.revert, args.dry_run, args.force)


if __name__ == "__main__":
    raise SystemExit(main())
