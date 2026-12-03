import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import record_p1_fixtures as rec  # noqa: E402


def release(*versions: str, yanked: tuple[str, ...] = ()) -> dict[str, list[dict[str, bool]]]:
    return {v: [{"yanked": v in yanked}] for v in versions}


def test_candidates_skip_latest_series_prereleases_and_yanked() -> None:
    pypi = {
        "info": {"version": "2.5.3"},
        "releases": release(
            "2.5.0",
            "2.5.3",
            "2.4.1",
            "2.4.9",
            "2.4.10rc1",
            "2.3.0",
            "2.3.2",
            "2.2.0",
            "1.9.0",
            yanked=("2.4.9",),
        ),
    }
    assert rec.pick_candidates(pypi) == ["2.4.1", "2.3.2"]


def test_candidates_limit_and_empty_release_ignored() -> None:
    pypi = {"info": {"version": "3.0.0"}, "releases": {**release("2.1.0", "2.0.0"), "2.2.0": []}}
    assert rec.pick_candidates(pypi, limit=1) == ["2.1.0"]
