"""Conventional Commit parser. Never raises: unparseable input is classified, not rejected."""

import re
from typing import Literal

from pydantic import BaseModel

Kind = Literal["conventional", "merge", "non_conventional"]

_TYPES = "feat|fix|perf|refactor|docs|test|build|ci|chore|style|revert"
_HEADER = re.compile(rf"^(?P<type>{_TYPES})(?:\((?P<scope>[^)]+)\))?(?P<bang>!)?: (?P<desc>\S.*)$")
_FOOTER = re.compile(r"^BREAKING[ -]CHANGE: (?P<note>.+)$", re.MULTILINE)


class ParsedCommit(BaseModel):
    sha: str
    kind: Kind
    type: str | None = None
    scope: str | None = None
    description: str = ""
    breaking: bool = False
    breaking_note: str = ""
    files: list[str] = []


def parse_commit(sha: str, message: str, files: list[str] | None = None) -> ParsedCommit:
    paths = list(files or [])
    text = message.replace("\r\n", "\n").strip()
    first, _, rest = text.partition("\n")
    if first.startswith("Merge "):
        return ParsedCommit(sha=sha, kind="merge", files=paths)
    m = _HEADER.match(first.strip())
    if not m:
        return ParsedCommit(sha=sha, kind="non_conventional", files=paths)
    footer = _FOOTER.search(rest)
    return ParsedCommit(
        sha=sha,
        kind="conventional",
        type=m["type"],
        scope=m["scope"],
        description=m["desc"],
        breaking=bool(m["bang"]) or footer is not None,
        breaking_note=footer["note"] if footer else "",
        files=paths,
    )
