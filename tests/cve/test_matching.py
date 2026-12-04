"""Affected-range matching: boundaries, withdrawn advisories, fixed-version choice, severity."""

from repopskit.cve.matching import is_affected, lowest_fixed
from repopskit.cve.osv import Advisory
from repopskit.cve.severity import extract_severity


def adv(
    events: list[dict[str, str]], versions: list[str] | None = None, **extra: object
) -> Advisory:
    return Advisory.model_validate(
        {
            "id": "X-1",
            "affected": [
                {
                    "package": {"name": "Foo_Bar", "ecosystem": "PyPI"},
                    "ranges": [{"type": "ECOSYSTEM", "events": events}],
                    "versions": versions or [],
                }
            ],
            **extra,
        }
    )


def test_introduced_inclusive_fixed_exclusive() -> None:
    a = adv([{"introduced": "1.0"}, {"fixed": "1.5"}])
    assert is_affected(a, "foo-bar", "1.0")
    assert is_affected(a, "foo-bar", "1.4.9")
    assert not is_affected(a, "foo-bar", "1.5")
    assert not is_affected(a, "foo-bar", "0.9")
    assert not is_affected(a, "foo-bar", "2.0")


def test_introduced_zero_means_all_earlier_versions() -> None:
    a = adv([{"introduced": "0"}, {"fixed": "0.0.31"}])
    assert is_affected(a, "foo-bar", "0.0.30")
    assert not is_affected(a, "foo-bar", "0.0.31")


def test_no_fixed_event_is_open_ended() -> None:
    assert is_affected(adv([{"introduced": "2.0"}]), "foo-bar", "99.0")


def test_two_intervals_in_one_range() -> None:
    a = adv([{"introduced": "1.0"}, {"fixed": "1.2"}, {"introduced": "2.0"}, {"fixed": "2.3"}])
    assert is_affected(a, "foo-bar", "1.1")
    assert not is_affected(a, "foo-bar", "1.2")
    assert not is_affected(a, "foo-bar", "1.9")
    assert is_affected(a, "foo-bar", "2.0")
    assert not is_affected(a, "foo-bar", "2.3")


def test_last_affected_is_inclusive() -> None:
    a = adv([{"introduced": "1.0"}, {"last_affected": "1.4"}])
    assert is_affected(a, "foo-bar", "1.4")
    assert not is_affected(a, "foo-bar", "1.4.1")


def test_explicit_versions_list_matches() -> None:
    a = adv([], versions=["1.0.0"])
    assert is_affected(a, "foo-bar", "1.0")  # packaging equality, not string equality


def test_other_package_or_ecosystem_not_affected() -> None:
    a = adv([{"introduced": "0"}])
    assert not is_affected(a, "other", "1.0")


def test_withdrawn_is_never_affected() -> None:
    a = adv([{"introduced": "0"}], withdrawn="2026-01-01T00:00:00Z")
    assert not is_affected(a, "foo-bar", "1.0")


def test_garbage_fixed_value_is_open_ended_not_fatal() -> None:
    a = adv([{"introduced": "0"}, {"fixed": "not-a-version"}])
    assert is_affected(a, "foo-bar", "1.0")


def test_garbage_introduced_is_treated_as_zero_not_dropped() -> None:
    a = adv([{"introduced": "not-a-version"}, {"fixed": "2.0"}])
    assert is_affected(a, "foo-bar", "1.0")
    assert not is_affected(a, "foo-bar", "2.0")


def test_lowest_fixed_at_or_above_pinned() -> None:
    a = adv([{"introduced": "0"}, {"fixed": "1.2"}, {"introduced": "2.0"}, {"fixed": "2.3"}])
    assert lowest_fixed(a, "foo-bar", "1.0") == "1.2"
    assert lowest_fixed(a, "foo-bar", "2.1") == "2.3"
    assert lowest_fixed(a, "foo-bar", "2.3") == "2.3"  # >= pinned
    assert lowest_fixed(a, "foo-bar", "3.0") is None


def test_lowest_fixed_none_when_no_fixed_event() -> None:
    assert lowest_fixed(adv([{"introduced": "0"}]), "foo-bar", "1.0") is None


def test_severity_uses_advisory_band() -> None:
    a = Advisory.model_validate(
        {"id": "X", "database_specific": {"severity": "MODERATE"},
         "severity": [{"type": "CVSS_V3", "score": "CVSS:3.1/AV:N"}]}
    )  # fmt: skip
    s = extract_severity(a)
    assert (s.band, s.cvss) == ("medium", "CVSS:3.1/AV:N")


def test_severity_unknown_when_absent_never_computed_from_vector() -> None:
    a = Advisory.model_validate(
        {"id": "X", "severity": [{"type": "CVSS_V3", "score": "CVSS:3.1/AV:N"}]}
    )
    s = extract_severity(a)
    assert s.band == "unknown"
    assert s.cvss == "CVSS:3.1/AV:N"


def test_severity_unrecognised_band_is_unknown() -> None:
    a = Advisory.model_validate({"id": "X", "database_specific": {"severity": "WEIRD"}})
    assert extract_severity(a).band == "unknown"
    assert extract_severity(Advisory.model_validate({"id": "X"})).band == "unknown"
