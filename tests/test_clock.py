"""Clock tests: FixedClock is deterministic and advanceable."""

from datetime import UTC, datetime, timedelta

from repopskit.clock import FixedClock, SystemClock


def test_fixed_clock_returns_same_instant_every_call() -> None:
    t = datetime(2026, 1, 1, tzinfo=UTC)
    clock = FixedClock(t)
    assert clock.now() == t
    assert clock.now() == t


def test_fixed_clock_advance_moves_time_forward() -> None:
    t = datetime(2026, 1, 1, tzinfo=UTC)
    clock = FixedClock(t)
    clock.advance(timedelta(hours=2))
    assert clock.now() == t + timedelta(hours=2)


def test_system_clock_returns_timezone_aware_utc() -> None:
    assert SystemClock().now().tzinfo is not None
