import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import before_after as ba  # noqa: E402


def test_count_updates_counts_only_update_lines() -> None:
    text = (
        "pydantic 2.13.5 -> 2.14.4 (minor)\nrequests 2.33.1 -> 2.34.2 (minor)\nno PyPI data: a, b"
    )
    assert ba.count_updates(text) == 2 and ba.count_updates("up to date: x") == 0


def test_count_vulns_counts_advisories_and_reachable_ones() -> None:
    text = (
        "jinja2 3.1.5 GHSA-cpwx-vrp4-4pq7 severity=medium fix=3.1.6\n"
        "  reachability: unreachable (4 file(s))\n"
        "python-multipart 0.0.30 GHSA-v9pg-7xvm-68hf severity=low fix=0.0.31\n"
        "  reachability: reachable (2 use(s) found)\n"
    )
    assert ba.count_vulns(text) == (2, 1)
    assert ba.count_vulns("no known vulnerabilities for the pinned versions") == (0, 0)


def test_parse_pytest_counts_progress_characters() -> None:
    text = "..F.   [ 50%]\n.E..s   [100%]\n"
    assert ba.parse_pytest(text) == {"passed": 6, "failed": 1, "error": 1}
    assert ba.parse_pytest("") == {"passed": 0, "failed": 0, "error": 0}
