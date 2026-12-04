"""Framework-implied reachability: a package used through a framework without being imported.

FastAPI/Starlette parse forms and uploads with python-multipart, so an app can exercise it
while importing only `fastapi`. The rules live in data/framework_implied.yml. A hit is an
inference from names, never proof: dynamic use and shadowing are not handled.
"""

import ast
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError

from repopskit.cve.reachability import _SKIP_DIRS, Evidence, ReachabilityResult, _aliases, _resolve
from repopskit.errors import ConfigError


class FrameworkRule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    frameworks: list[str]  # top-level modules; one must be imported in the same file
    names: list[str]  # framework objects whose use triggers the rule
    calls: list[str] = []  # "<variable>.<method>" calls that trigger the rule


def load_framework_implied(path: Path) -> dict[str, FrameworkRule]:
    if not path.is_file():
        return {}
    try:
        raw = yaml.safe_load(path.read_text("utf-8")) or {}
        if not isinstance(raw, dict):
            raise ConfigError(f"{path}: top level must be a mapping")
        return {str(k): FrameworkRule.model_validate(v) for k, v in raw.items()}
    except (OSError, yaml.YAMLError, ValidationError) as e:
        raise ConfigError(f"bad framework file {path}: {e}") from e


def scan_framework_source(file: str, text: str, rule: FrameworkRule) -> list[Evidence]:
    """Trigger evidence for one file. Raises SyntaxError/ValueError if it cannot be parsed."""
    tree = ast.parse(text)
    names, imports = _aliases(tree)
    if not any(module.split(".")[0] in rule.frameworks for _, _, module, _ in imports):
        return []
    calls = [c.split(".", 1) for c in rule.calls if "." in c]
    out: dict[tuple[int, str], Evidence] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute | ast.Name):
            q = _resolve(node, names)
            if q and q.split(".")[0] in rule.frameworks and q.rsplit(".", 1)[-1] in rule.names:
                out[(node.lineno, q)] = Evidence(
                    file=file, line=node.lineno, kind="framework", name=q
                )
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and [node.func.value.id, node.func.attr] in calls
        ):
            label = f"{node.func.value.id}.{node.func.attr}()"
            out[(node.lineno, label)] = Evidence(
                file=file, line=node.lineno, kind="framework", name=label
            )
    return list(out.values())


def apply_framework(
    result: ReachabilityResult,
    root: Path,
    package: str,
    rules: dict[str, FrameworkRule],
) -> ReachabilityResult:
    """Add framework trigger evidence for a listed package; any other package is unchanged.

    Direct evidence stays first and keeps the result non-indirect. With no direct evidence a
    trigger makes the result reachable and `indirect`."""
    rule = rules.get(package)
    if rule is None:
        return result
    found: list[Evidence] = []
    for p in sorted(root.rglob("*.py")):
        rel = p.relative_to(root)
        if any(part in _SKIP_DIRS for part in rel.parts):
            continue
        try:
            found += scan_framework_source(rel.as_posix(), p.read_text("utf-8"), rule)
        except (SyntaxError, ValueError, OSError):
            continue  # already listed in result.unparsed by scan_tree
    if not found:
        return result
    return result.model_copy(
        update={
            "status": "reachable",
            "evidence": [*result.evidence, *found],
            "indirect": not result.evidence,
        }
    )
