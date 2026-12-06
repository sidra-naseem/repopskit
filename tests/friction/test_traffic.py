import pytest

from repopskit.config import TrafficSettings
from repopskit.friction.traffic import plan_traffic
from tests.friction.helpers import history, pr

CFG = TrafficSettings()


def labels(p, number):  # type: ignore[no-untyped-def]
    return next(x.labels for x in p.labels if x.number == number)


def test_labels_come_from_changed_path_prefixes() -> None:
    p = plan_traffic(
        history(prs=[pr(1, files=("app/a.py", "tests/t.py", "README.md"), lines=None)]).prs, CFG
    )
    assert labels(p, 1) == ("area:app", "area:tests")


def test_bot_prs_get_the_bot_label_and_unknown_paths_none() -> None:
    p = plan_traffic([pr(1, author="x[bot]", bot=True, files=("zzz.txt",), lines=None)], CFG)
    assert labels(p, 1) == ("bot",)


@pytest.mark.parametrize(
    ("lines", "label"), [(50, "size:S"), (51, "size:M"), (400, "size:M"), (401, "size:L")]
)
def test_size_label_boundaries(lines: int, label: str) -> None:
    p = plan_traffic([pr(1, lines=lines, files=("zzz",))], CFG)
    assert label in labels(p, 1)


def test_unknown_size_gets_no_size_label() -> None:
    assert labels(plan_traffic([pr(1, lines=None, files=("zzz",))], CFG), 1) == ()


def test_identical_bot_prs_are_one_duplicate_group_keeping_the_oldest() -> None:
    prs = [
        pr(n, author="b[bot]", bot=True, title="bump jinja2", files=("requirements.txt",))
        for n in (37, 38, 39, 40)
    ]
    p = plan_traffic(prs, CFG)
    (g,) = p.duplicates
    assert g.keep == 37 and g.close == (38, 39, 40) and g.numbers == (37, 38, 39, 40)


def test_different_files_or_titles_are_not_duplicates() -> None:
    prs = [
        pr(1, title="a", files=("x",)),
        pr(2, title="a", files=("y",)),
        pr(3, title="b", files=("x",)),
    ]
    assert plan_traffic(prs, CFG).duplicates == ()


def test_closed_prs_are_ignored_by_duplicate_detection() -> None:
    prs = [pr(1, title="a"), pr(2, title="a", state="closed")]
    assert plan_traffic(prs, CFG).duplicates == ()


@pytest.mark.parametrize(("n", "flagged"), [(3, False), (4, True)])
def test_bot_spam_is_more_than_the_open_limit_from_one_bot(n: int, flagged: bool) -> None:
    prs = [
        pr(i, author="b[bot]", bot=True, title=f"t{i}", files=(f"f{i}",)) for i in range(1, n + 1)
    ]
    assert bool(plan_traffic(prs, CFG).spam) is flagged


def test_distinct_titles_on_the_same_file_suggest_one_batch() -> None:
    prs = [
        pr(i, author="b[bot]", bot=True, title=f"bump p{i}", files=("requirements.txt",))
        for i in (1, 2, 3)
    ]
    (b,) = plan_traffic(prs, CFG).batches
    assert b.numbers == (1, 2, 3) and b.files == ("requirements.txt",)


def test_plan_is_deterministic() -> None:
    prs = [pr(i, title="t", files=("a",)) for i in (3, 1, 2)]
    assert plan_traffic(prs, CFG) == plan_traffic(list(reversed(prs)), CFG)
