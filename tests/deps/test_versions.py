from datetime import UTC, datetime

import pytest

from repopskit.deps.versions import ReleaseInfo, bump_level, choose_target, is_prerelease

T = datetime(2026, 1, 1, tzinfo=UTC)


def rel(v: str, yanked: bool = False) -> ReleaseInfo:
    return ReleaseInfo(version=v, uploaded=T, yanked=yanked)


@pytest.mark.parametrize(
    ("cur", "new", "lvl"),
    [
        ("1.2.3", "1.2.4", "patch"),
        ("1.2.3", "1.3.0", "minor"),
        ("1.2.3", "2.0.0", "major"),
        ("0.0.30", "0.0.34", "patch"),
        ("0.5.0", "0.6.0", "minor"),
        ("1.2", "1.2.1", "patch"),
    ],
)
def test_bump_level(cur: str, new: str, lvl: str) -> None:
    assert bump_level(cur, new) == lvl


@pytest.mark.parametrize("v", ["2.0.0a1", "2.0.0b2", "2.0.0rc1", "2.0.0.dev1", "2.0.dev3"])
def test_prerelease(v: str) -> None:
    assert is_prerelease(v)


def test_final_not_prerelease() -> None:
    assert not is_prerelease("2.0.0") and not is_prerelease("2.0.0.post1")


def test_choose_skips_yanked_and_prerelease() -> None:
    rels = [
        rel("1.0.0"),
        rel("1.1.0"),
        rel("1.2.0", yanked=True),
        rel("1.3.0rc1"),
        rel("1.3.0.dev1"),
    ]
    t = choose_target(rels, "1.0.0")
    assert t is not None and t.version == "1.1.0"


def test_choose_none_when_current_is_newest() -> None:
    assert choose_target([rel("1.0.0"), rel("0.9.0")], "1.0.0") is None


def test_choose_ignores_unparsable_versions() -> None:
    t = choose_target([rel("0.12.01x"), rel("1.1.0")], "1.0.0")
    assert t is not None and t.version == "1.1.0"
