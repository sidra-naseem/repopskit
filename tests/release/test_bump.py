import pytest

from repopskit.errors import VersionError
from repopskit.release.bump import compute_bump, next_version
from repopskit.release.commits import parse_commit


def cs(*msgs: str):  # type: ignore[no-untyped-def]
    return [parse_commit(str(i), m) for i, m in enumerate(msgs)]


MATRIX = [
    (["fix: a"], "1.2.3", True, "patch"),
    (["perf: a"], "1.2.3", True, "patch"),
    (["feat: a", "fix: b"], "1.2.3", True, "minor"),
    (["feat!: a", "feat: b"], "1.2.3", True, "major"),
    (["fix: a\n\nBREAKING CHANGE: x"], "1.2.3", True, "major"),
    (["feat!: a"], "0.4.1", True, "minor"),
    (["feat!: a"], "0.4.1", False, "major"),
    (["feat: a"], "0.4.1", True, "minor"),
    (["fix: a"], "0.4.1", True, "patch"),
    (["docs: a", "chore: b", "ci: c"], "1.0.0", True, None),
    (["Update readme", "Merge branch 'x'"], "1.0.0", True, None),
    ([], "1.0.0", True, None),
]


@pytest.mark.parametrize("msgs,cur,flag,expected", MATRIX)
def test_matrix(msgs, cur, flag, expected):  # type: ignore[no-untyped-def]
    assert compute_bump(cs(*msgs), cur, pre_1_0_breaking_bumps_minor=flag) == expected


@pytest.mark.parametrize(
    "cur,bump,new",
    [
        ("1.2.3", "patch", "1.2.4"),
        ("1.2.3", "minor", "1.3.0"),
        ("1.2.3", "major", "2.0.0"),
        ("0.4.1", "minor", "0.5.0"),
        ("v1.0.0", "patch", "1.0.1"),
    ],
)
def test_next_version(cur, bump, new):  # type: ignore[no-untyped-def]
    assert next_version(cur, bump) == new


def test_bad_version_raises() -> None:
    with pytest.raises(VersionError):
        next_version("1.2", "patch")
