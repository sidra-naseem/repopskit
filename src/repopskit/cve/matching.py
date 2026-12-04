"""Affected-range matching with packaging.version (introduced inclusive, fixed exclusive)."""

from packaging.version import InvalidVersion, Version

from repopskit.cve.models import Advisory, OsvAffected, OsvRange
from repopskit.deps.parser import normalize_name


def _v(s: str | None) -> Version | None:
    if s is None:
        return None
    try:
        return Version(s)
    except InvalidVersion:
        return None  # an unparsable bound is ignored rather than guessed


def _for_package(adv: Advisory, name: str) -> list[OsvAffected]:
    want = normalize_name(name)
    return [
        a
        for a in adv.affected
        if a.package.ecosystem.lower() == "pypi" and normalize_name(a.package.name) == want
    ]


def _in_range(rng: OsvRange, v: Version) -> bool:
    """Walk events in order, tracking the open interval start; `introduced` 0 matches all."""
    start: Version | None = None
    for ev in rng.events:
        if ev.introduced is not None:
            # an unparsable bound is treated as "0": over-reporting beats a false negative
            start = _v(ev.introduced) or Version("0")
        elif ev.fixed is not None and start is not None:
            end = _v(ev.fixed)
            if end is not None and start <= v < end:
                return True
            if end is not None:
                start = None
        elif ev.last_affected is not None and start is not None:
            end = _v(ev.last_affected)
            if end is not None and start <= v <= end:
                return True
            if end is not None:
                start = None
    return start is not None and v >= start  # still open: no fixed/last_affected seen


def is_affected(adv: Advisory, name: str, version: str) -> bool:
    """True if `version` of PyPI package `name` is in an affected range. Withdrawn: never."""
    if adv.withdrawn:
        return False
    v = _v(version)
    if v is None:
        return False
    for a in _for_package(adv, name):
        if any(_v(x) == v for x in a.versions):
            return True
        if any(r.type == "ECOSYSTEM" and _in_range(r, v) for r in a.ranges):
            return True
    return False


def lowest_fixed(adv: Advisory, name: str, pinned: str) -> str | None:
    """Lowest `fixed` event version >= pinned, as written in the advisory; None if none."""
    p = _v(pinned)
    if p is None:
        return None
    best: tuple[Version, str] | None = None
    for a in _for_package(adv, name):
        for r in a.ranges:
            for ev in r.events:
                fv = _v(ev.fixed)
                if ev.fixed is None or fv is None or fv < p:
                    continue
                if best is None or fv < best[0]:
                    best = (fv, ev.fixed)
    return best[1] if best else None
