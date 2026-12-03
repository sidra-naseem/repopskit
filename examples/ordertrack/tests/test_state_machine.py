import itertools

import pytest

from app.schemas import Status
from app.state_machine import InvalidTransition, can_transition, check_transition, next_states

ALLOWED = [
    (Status.created, Status.paid),
    (Status.created, Status.cancelled),
    (Status.paid, Status.shipped),
    (Status.paid, Status.cancelled),
    (Status.shipped, Status.delivered),
]
DISALLOWED = [p for p in itertools.product(Status, Status) if p not in ALLOWED]


def test_allowed_transitions() -> None:
    for src, dst in ALLOWED:
        assert can_transition(src, dst)
        check_transition(src, dst)


def test_disallowed_transitions() -> None:
    assert len(DISALLOWED) == 20
    for src, dst in DISALLOWED:
        assert not can_transition(src, dst)
        with pytest.raises(InvalidTransition):
            check_transition(src, dst)


@pytest.mark.parametrize("terminal", [Status.delivered, Status.cancelled])
def test_terminal_states_have_no_exits(terminal: Status) -> None:
    assert next_states(terminal) == []


def test_next_states_sorted_and_complete() -> None:
    assert next_states(Status.created) == [Status.cancelled, Status.paid]
    assert next_states(Status.paid) == [Status.cancelled, Status.shipped]
    assert next_states(Status.shipped) == [Status.delivered]


def test_invalid_transition_message() -> None:
    with pytest.raises(InvalidTransition, match="delivered -> paid"):
        check_transition(Status.delivered, Status.paid)
