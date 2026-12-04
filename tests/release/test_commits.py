import pytest

from repopskit.release.commits import parse_commit

CASES = [
    ("feat: add x", "feat", None, "add x", False, "conventional"),
    ("fix(api): handle none", "fix", "api", "handle none", False, "conventional"),
    ("feat(api)!: version payload", "feat", "api", "version payload", True, "conventional"),
    ("refactor!: drop old", "refactor", None, "drop old", True, "conventional"),
    ("feat: x\n\nbody\n\nBREAKING CHANGE: removes y", "feat", None, "x", True, "conventional"),
    ("fix: x\n\nBREAKING-CHANGE: z", "fix", None, "x", True, "conventional"),
    ("fix: x (#12)", "fix", None, "x (#12)", False, "conventional"),
    ("Merge pull request #5 from a/b", None, None, "", False, "merge"),
    ("Merge branch 'main' into dev", None, None, "", False, "merge"),
    ("Update readme", None, None, "", False, "non_conventional"),
    ("", None, None, "", False, "non_conventional"),
    ("feat add x", None, None, "", False, "non_conventional"),
    ("FEAT: shout", None, None, "", False, "non_conventional"),
    ("wip: unknown type", None, None, "", False, "non_conventional"),
]


@pytest.mark.parametrize("msg,type_,scope,desc,breaking,kind", CASES)
def test_parse(msg, type_, scope, desc, breaking, kind):  # type: ignore[no-untyped-def]
    c = parse_commit("abc1234", msg)
    assert (c.kind, c.type, c.scope, c.description, c.breaking) == (
        kind,
        type_,
        scope,
        desc,
        breaking,
    )


def test_footer_text_kept_and_files_carried() -> None:
    c = parse_commit("s", "feat: x\n\nBREAKING CHANGE: removes y", ["app/a.py"])
    assert c.breaking_note == "removes y"
    assert c.files == ["app/a.py"]


def test_breaking_word_in_body_is_not_footer() -> None:
    assert not parse_commit("s", "fix: x\n\nthis is not a BREAKING CHANGE: really").breaking
