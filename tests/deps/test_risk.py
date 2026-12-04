from datetime import UTC, datetime

from repopskit.deps.risk import WEIGHTS, RiskInput, risk_score

NOW = datetime(2026, 12, 1, tzinfo=UTC)
FRESH = datetime(2026, 6, 1, tzinfo=UTC)


def score(**kw) -> int:  # type: ignore[no-untyped-def]
    base = {"bump": "patch", "current_version": "1.2.3", "last_release_at": FRESH}
    return risk_score(RiskInput(**{**base, **kw}), NOW).score


def test_weights_constant_matches_architecture() -> None:
    assert WEIGHTS == {
        "bump_patch": 5, "bump_minor": 20, "bump_major": 45, "pre_1_0_minor": 10,
        "changelog_keyword": 15, "ci_failing": 30, "stale_package": 10, "fixes_advisory": -10,
    }  # fmt: skip


def test_bump_levels() -> None:
    assert score(bump="patch") == 5
    assert score(bump="minor") == 20
    assert score(bump="major") == 45


def test_pre_1_0_minor_adds_10() -> None:
    assert score(bump="minor", current_version="0.5.0") == 30


def test_pre_1_0_patch_or_major_no_bonus() -> None:
    assert score(bump="patch", current_version="0.0.30") == 5
    assert score(bump="major", current_version="0.5.0") == 45


def test_changelog_keyword_once() -> None:
    assert score(changelog="This is a BREAKING change") == 20
    assert score(changelog="removed and deprecated; migration needed; breaking") == 20


def test_each_keyword_triggers() -> None:
    for k in ("breaking", "removed", "deprecated", "migration"):
        assert score(changelog=f"x {k} y") == 20


def test_no_keyword_no_points() -> None:
    assert score(changelog="bug fixes and speedups") == 5


def test_ci_failing_adds_30_green_and_unknown_do_not() -> None:
    assert score(ci="failing") == 35
    assert score(ci="green") == 5
    assert score(ci="unknown") == 5


def test_stale_over_two_years() -> None:
    assert score(last_release_at=datetime(2024, 11, 30, tzinfo=UTC)) == 15


def test_not_stale_at_exactly_two_years() -> None:
    assert score(last_release_at=datetime(2024, 12, 1, tzinfo=UTC)) == 5


def test_unknown_release_date_is_not_stale() -> None:
    assert score(last_release_at=None) == 5


def test_advisory_subtracts_10_floor_0() -> None:
    assert score(bump="minor", fixes_advisory=True) == 10
    assert score(bump="patch", fixes_advisory=True) == 0


def test_cap_100() -> None:
    s = score(
        bump="major", current_version="0.1.0", changelog="breaking", ci="failing",
        last_release_at=datetime(2020, 1, 1, tzinfo=UTC),
    )  # fmt: skip
    assert s == 100


def test_parts_explain_score() -> None:
    r = risk_score(RiskInput(bump="minor", current_version="0.5.0", ci="failing"), NOW)
    assert r.parts == {"bump_minor": 20, "pre_1_0_minor": 10, "ci_failing": 30}
    assert r.score == 60
