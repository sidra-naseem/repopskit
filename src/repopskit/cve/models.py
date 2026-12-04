"""OSV advisory payload models: only fields RepOpsKit uses, all optional-safe."""

from typing import Any

from pydantic import BaseModel, ConfigDict


class _Ext(BaseModel):
    model_config = ConfigDict(extra="ignore")


class OsvPackage(_Ext):
    name: str = ""
    ecosystem: str = ""


class OsvEvent(_Ext):
    introduced: str | None = None
    fixed: str | None = None
    last_affected: str | None = None


class OsvRange(_Ext):
    type: str = ""
    events: list[OsvEvent] = []


class OsvAffected(_Ext):
    package: OsvPackage = OsvPackage()
    ranges: list[OsvRange] = []
    versions: list[str] = []
    ecosystem_specific: dict[str, Any] = {}


class OsvSeverityEntry(_Ext):
    type: str = ""
    score: str = ""


class OsvReference(_Ext):
    type: str = ""
    url: str = ""


class Advisory(_Ext):
    id: str
    aliases: list[str] = []
    summary: str = ""
    details: str = ""
    published: str | None = None
    modified: str | None = None
    withdrawn: str | None = None
    severity: list[OsvSeverityEntry] = []
    database_specific: dict[str, Any] = {}
    affected: list[OsvAffected] = []
    references: list[OsvReference] = []
