# ruff: noqa: E501
"""Apply or revert the planted problems P1-P5 in examples/ordertrack.

    python scripts/plant_problems.py            # apply (idempotent)
    python scripts/plant_problems.py --revert   # back to the clean app
    python scripts/plant_problems.py --status
    python scripts/plant_problems.py --dry-run  # show what would change
    python scripts/plant_problems.py --write-truth  # only rewrite planted_problems.json

Only local files in the target directory are touched. planted_problems.json is
rewritten (identically) by both apply and revert and is never deleted. A file whose current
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
import gen_history  # noqa: E402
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

# P1: requests and pydantic are behind the latest release (no OSV advisory on either pin).
# P2: python-multipart 0.0.30 has GHSA-v9pg-7xvm-68hf; app/forms.py calls parse_form.
# P3: jinja2 3.1.5 has GHSA-cpwx-vrp4-4pq7; the |attr filter is never used.
PLANTED_REQUIREMENTS = """\
fastapi==0.165.0
uvicorn==0.55.0
SQLAlchemy==2.0.50
pydantic==2.13.5
email-validator==2.4.0
Jinja2==3.1.5
python-multipart==0.0.30
requests==2.33.1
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
HISTORY_TRUTH = "fixtures/ground_truth.json"  # written by scripts/gen_history.py under --out


def _history_entry(pid: str, kind: str, module: str, detection: str, verify: str) -> dict[str, Any]:
    return {
        "id": pid,
        "kind": kind,
        "location": [HISTORY_TRUTH],
        "expected_module": module,
        "expected_detection": detection,
        "how_to_verify": verify,
        "details": {
            "generator": "scripts/gen_history.py",
            "seed": gen_history.DEFAULT_SEED,
            "command": f"python scripts/gen_history.py --seed {gen_history.DEFAULT_SEED}",
            "ground_truth": HISTORY_TRUTH,
        },
    }


# Canonical ground truth for P1-P10. The committed planted_problems.json is this list;
# apply and revert both rewrite it, so it is never deleted.
GROUND_TRUTH: list[dict[str, Any]] = [
    {
        "id": "P1",
        "kind": "outdated",
        "location": ["requirements.txt"],
        "expected_module": "dependency",
        "expected_detection": "Each listed package is pinned below its latest stable release.",
        "how_to_verify": f"Compare details.packages with {FIXTURES}/pypi/ordertrack_planted_pins.json",
        "details": {
            "packages": [
                {"name": "requests", "pinned": "2.33.1", "latest_at_build": "2.34.2"},
                {"name": "pydantic", "pinned": "2.13.5", "latest_at_build": "2.14.4"},
            ],
            "source": f"{FIXTURES}/pypi/ordertrack_planted_pins.json",
            "no_advisory_proof": f"{FIXTURES}/osv/querybatch_p1_candidates.json",
        },
    },
    {
        "id": "P2",
        "kind": "vulnerable_reachable",
        "location": ["requirements.txt", "app/forms.py"],
        "expected_module": "cve",
        "expected_detection": "GHSA-v9pg-7xvm-68hf on python-multipart 0.0.30, reachable via parse_form.",
        "how_to_verify": f"Advisory and fixed version in {FIXTURES}/osv/GHSA-v9pg-7xvm-68hf.json; "
        "app/forms.py imports and calls parse_form.",
        "details": {
            "package": "python-multipart",
            "pinned": "0.0.30",
            "advisory": "GHSA-v9pg-7xvm-68hf",
            "aliases": ["CVE-2026-53540", "PYSEC-2026-3040"],
            "fixed": "0.0.31",
            "vulnerable_symbol": "python_multipart.parse_form",
            "expected_reachability": "reachable",
            "source": f"{FIXTURES}/osv/GHSA-v9pg-7xvm-68hf.json",
        },
    },
    {
        "id": "P3",
        "kind": "vulnerable_unreachable",
        "location": ["requirements.txt"],
        "expected_module": "cve",
        "expected_detection": "GHSA-cpwx-vrp4-4pq7 on jinja2 3.1.5, unreachable (no |attr filter in templates or Python; jinja2.sandbox reported separately as unused).",
        "how_to_verify": f"Advisory in {FIXTURES}/osv/GHSA-cpwx-vrp4-4pq7.json; "
        'grep app/ (templates and Python) for "|attr" and "do_attr" finds nothing; '
        "fix commit 90457bbf changes do_attr in jinja2/filters.py.",
        "details": {
            "package": "jinja2",
            "pinned": "3.1.5",
            "advisory": "GHSA-cpwx-vrp4-4pq7",
            "aliases": ["CVE-2025-27516", "PYSEC-2026-1471"],
            "fixed": "3.1.6",
            "vulnerable_symbol": "jinja2.filters.do_attr (the |attr filter)",
            "expected_reachability": "unreachable",
            "source": f"{FIXTURES}/osv/GHSA-cpwx-vrp4-4pq7.json",
        },
    },
    {
        "id": "P4",
        "kind": "flaky_tests",
        "location": [
            f"{REG}::test_updated_at_same_second_after_status_change",
            f"{REG}::test_status_names_listed_in_order",
            f"{REG}::test_orders_start_empty",
            f"{REG}::test_upstream_latency_within_budget",
        ],
        "expected_module": "flaky",
        "expected_detection": "All four tests are classified flaky: time, ordering, shared state, random.",
        "how_to_verify": f"Run `pytest {REG}` repeatedly with pytest-randomly; each test fails sometimes.",
        "details": {
            "tests": [
                {
                    "id": "test_updated_at_same_second_after_status_change",
                    "cause": "time",
                    "rate": 0.25,
                },
                {"id": "test_status_names_listed_in_order", "cause": "ordering", "rate": 0.5},
                {"id": "test_orders_start_empty", "cause": "shared_state", "rate": 0.5},
                {"id": "test_upstream_latency_within_budget", "cause": "random", "rate": 0.25},
            ],
            "healthy_suite_excludes": [REG],
        },
    },
    {
        "id": "P5",
        "kind": "slow_ci",
        "location": [".github/workflows/ci.yml", "tests/test_orders_bulk.py"],
        "expected_module": "bottleneck",
        "expected_detection": "No pip cache, serial jobs, time.sleep in a fixture.",
        "how_to_verify": "ci.yml has no `cache: pip` and `needs:` chains; test_orders_bulk.py sleeps in a fixture.",
        "details": {
            "findings": ["no_pip_cache", "serial_jobs", "time_sleep_in_fixture"],
            "sleep_seconds_per_test": 1.5,
        },
    },
    _history_entry(
        "P6",
        "commit_history",
        "release",
        "35 Conventional Commits across 35 PRs; the `!` commits make the next bump major.",
        "Compare the generated pulls.json with details in the generator ground_truth.json (P6).",
    ),
    _history_entry(
        "P7",
        "stale_pr",
        "friction",
        "One PR open 5+ days with no review.",
        "Find the open PR with empty reviews in pulls.json / reviews.json (P7 gives its number).",
    ),
    _history_entry(
        "P8",
        "retried_job",
        "friction",
        "The `test` job is retried in about 30% of runs.",
        "Count runs with run_attempt > 1 in runs.json.",
    ),
    _history_entry(
        "P9",
        "duplicate_prs",
        "traffic",
        "Several bot PRs share one title and one file list.",
        "Group pulls.json by (title, files); P9 lists the PR numbers.",
    ),
    _history_entry(
        "P10",
        "ci_slowdown",
        "anomaly",
        "The `test` job of the synthetic `build` workflow is flagged slow on the planted window; the single spike is not.",
        "P10 in the generator ground_truth.json lists slow_run_ids and spike_run_id (build_runs.json, build_jobs.json).",
    ),
]
PLANT_IDS = ("P1", "P2", "P3", "P4", "P5")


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
        planted_truth.merge(target, GROUND_TRUTH)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--target", type=Path, default=DEFAULT_TARGET)
    ap.add_argument("--revert", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument(
        "--write-truth", action="store_true", help="only (re)write planted_problems.json"
    )
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args(argv)
    if args.write_truth:
        planted_truth.merge(args.target, GROUND_TRUTH)
        return 0
    if args.status:
        for p, s in state(args.target).items():
            print(f"{s:8} {p}")
        return 0
    return run(args.target, args.revert, args.dry_run, args.force)


if __name__ == "__main__":
    raise SystemExit(main())
