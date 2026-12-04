"""Group updates per (ecosystem, bump level): one PR per group (config group_by)."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from repopskit.deps.flow import Update

_ORDER = ("patch", "minor", "major")


def group_updates(updates: "list[Update]") -> "dict[str, list[Update]]":
    out: dict[str, list[Update]] = {}
    for level in _ORDER:
        members = sorted((u for u in updates if u.bump == level), key=lambda u: u.name)
        if members:
            out[f"pypi/{level}"] = members
    return out
