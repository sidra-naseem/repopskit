"""Pure order state machine."""

from app.schemas import Status

ALLOWED: dict[Status, frozenset[Status]] = {
    Status.created: frozenset({Status.paid, Status.cancelled}),
    Status.paid: frozenset({Status.shipped, Status.cancelled}),
    Status.shipped: frozenset({Status.delivered}),
    Status.delivered: frozenset(),
    Status.cancelled: frozenset(),
}


class InvalidTransition(Exception):  # noqa: N818
    def __init__(self, src: Status, dst: Status) -> None:
        super().__init__(f"invalid transition {src.value} -> {dst.value}")
        self.src = src
        self.dst = dst


def can_transition(src: Status, dst: Status) -> bool:
    return dst in ALLOWED[src]


def check_transition(src: Status, dst: Status) -> None:
    if not can_transition(src, dst):
        raise InvalidTransition(src, dst)


def next_states(src: Status) -> list[Status]:
    return sorted(ALLOWED[src], key=lambda s: s.value)
