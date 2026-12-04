"""Loader for data/vuln_symbols.yml: curated advisory -> affected symbols, each with a source."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError

from repopskit.errors import ConfigError


class SymbolEntry(BaseModel):
    """`stated`: advisory names the symbol. `inferred`: a human read it from the advisory text."""

    model_config = ConfigDict(extra="forbid")
    package: str
    symbols: list[str]
    source: str
    confidence: Literal["stated", "inferred"]
    note: str = ""
    template_filters: list[str] = []  # Jinja filter names to look for as `|name` in templates
    context_symbols: list[str] = []  # reported on a separate line; never change the status
    precondition: str = ""  # what an attacker needs; informational, never changes the status


def load_symbols(path: Path) -> dict[str, SymbolEntry]:
    if not path.is_file():
        return {}
    try:
        raw = yaml.safe_load(path.read_text("utf-8")) or {}
        if not isinstance(raw, dict):
            raise ConfigError(f"{path}: top level must be a mapping")
        return {str(k): SymbolEntry.model_validate(v) for k, v in raw.items()}
    except (OSError, yaml.YAMLError, ValidationError) as e:
        raise ConfigError(f"bad symbols file {path}: {e}") from e
