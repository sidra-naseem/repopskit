"""requirements.txt parser. Only exact `==` pins are supported; everything else is reported."""

import re

from packaging.version import InvalidVersion, Version
from pydantic import BaseModel

_PIN = re.compile(
    r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[(?P<extras>[^\]]*)\])?\s*"
    r"==\s*(?P<version>[^\s;]+)\s*(?:;\s*(?P<marker>.+))?$"
)
_HASHES = re.compile(r"(\s+--hash=\S+)+\s*$")
_COMMENT = re.compile(r"(^|\s)#.*$")


class Pin(BaseModel):
    name: str
    version: str
    extras: list[str] = []
    marker: str | None = None
    line: int


class UnsupportedLine(BaseModel):
    line: int
    text: str
    reason: str


class ParsedRequirements(BaseModel):
    pins: list[Pin] = []
    unsupported: list[UnsupportedLine] = []


def normalize_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _logical_lines(text: str) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    buf = ""
    start = 0
    for i, raw in enumerate(text.splitlines(), 1):
        if not buf:
            start = i
        stripped = raw.rstrip()
        if stripped.endswith("\\"):
            buf += stripped[:-1] + " "
            continue
        out.append((start, buf + raw))
        buf = ""
    if buf:
        out.append((start, buf))
    return out


def _why_unsupported(body: str) -> str:
    if body.startswith("-"):
        return "option or include line"
    if "://" in body or " @ " in body:
        return "URL or VCS requirement"
    if re.search(r"(~=|!=|<=|>=|<|>|===)", body):
        return "not an exact == pin"
    if "*" in body:
        return "wildcard version"
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*(\[[^\]]*\])?", body):
        return "no version specifier"
    return "unparseable line"


def parse_requirements(text: str) -> ParsedRequirements:
    result = ParsedRequirements()
    for line_no, raw in _logical_lines(text):
        body = _COMMENT.sub("", raw).strip()
        if not body:
            continue
        body = _HASHES.sub("", body).strip()
        m = _PIN.match(body)
        if not m:
            result.unsupported.append(
                UnsupportedLine(line=line_no, text=body, reason=_why_unsupported(body))
            )
            continue
        try:
            Version(m["version"])
        except InvalidVersion:
            result.unsupported.append(
                UnsupportedLine(line=line_no, text=body, reason="invalid version")
            )
            continue
        extras = sorted(e.strip() for e in (m["extras"] or "").split(",") if e.strip())
        result.pins.append(
            Pin(
                name=normalize_name(m["name"]),
                version=m["version"],
                extras=extras,
                marker=m["marker"].strip() if m["marker"] else None,
                line=line_no,
            )
        )
    return result
