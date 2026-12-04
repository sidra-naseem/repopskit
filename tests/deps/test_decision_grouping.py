import pytest

from repopskit.config import AutoMergeSettings
from repopskit.deps.decision import decide_auto_merge
from repopskit.deps.flow import Update
from repopskit.deps.grouping import group_updates
from repopskit.deps.risk import RiskResult

ON = AutoMergeSettings(enabled=True, max_risk_score=20, allowed_bumps=["patch", "minor"])


def d(cfg=ON, name="a", bump="patch", score=5, ci="green"):  # type: ignore[no-untyped-def]
    return decide_auto_merge(cfg, name, bump, score, ci)


def test_all_conditions_met() -> None:
    assert d().allowed


def test_policy_disabled() -> None:
    r = d(AutoMergeSettings(enabled=False))
    assert not r.allowed and "disabled" in " ".join(r.reasons)


def test_bump_not_allowed() -> None:
    assert not d(bump="major").allowed


def test_score_boundary() -> None:
    assert d(score=20).allowed
    assert not d(score=21).allowed


@pytest.mark.parametrize("ci", ["failing", "unknown"])
def test_ci_must_be_green(ci: str) -> None:
    assert not d(ci=ci).allowed


def test_ci_not_required_when_config_says_so() -> None:
    cfg = ON.model_copy(update={"require_green_ci": False})
    assert d(cfg, ci="unknown").allowed


def test_excluded_package_case_insensitive() -> None:
    cfg = ON.model_copy(update={"exclude": ["Django_Q"]})
    assert not d(cfg, name="django-q").allowed
    assert d(cfg, name="other").allowed


def test_reasons_list_every_failure() -> None:
    r = d(bump="major", score=90, ci="failing")
    assert len(r.reasons) == 3


def upd(name: str, bump: str) -> Update:
    return Update(
        name=name, current="1.0.0", target="1.0.1", bump=bump,  # type: ignore[arg-type]
        risk=RiskResult(score=5, parts={}),
    )  # fmt: skip


def test_grouping_by_bump_sorted() -> None:
    g = group_updates([upd("b", "minor"), upd("a", "patch"), upd("c", "minor"), upd("d", "major")])
    assert list(g) == ["pypi/patch", "pypi/minor", "pypi/major"]
    assert [u.name for u in g["pypi/minor"]] == ["b", "c"]


def test_grouping_empty() -> None:
    assert group_updates([]) == {}
