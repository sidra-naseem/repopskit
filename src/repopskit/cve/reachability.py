"""AST reachability: does the repo import or use an advisory's affected symbols?

Static and name-based: dynamic imports, transitive use by other libraries and name shadowing
are not detected, so `unreachable` is never reported as "safe".
"""

import ast
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

Status = Literal["reachable", "unreachable", "unknown"]
Kind = Literal["call", "use", "import", "star-import"]

LIMITS = (
    "Limits: dynamic imports (importlib, __import__, eval) and transitive use by other "
    "libraries are not detected; name shadowing is ignored."
)
_SKIP_DIRS = {
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".git",
    "site-packages",
    ".tox",
}
_RANK: dict[str, int] = {"call": 0, "use": 1, "import": 2, "star-import": 3}


class Evidence(BaseModel):
    file: str
    line: int
    kind: Kind
    name: str


class ReachabilityResult(BaseModel):
    status: Status
    evidence: list[Evidence] = []
    symbols: list[str] = []
    confidence: Literal["stated", "inferred"] = "stated"
    unparsed: list[str] = []
    limits: str = LIMITS

    @property
    def treated_as_reachable(self) -> bool:
        return self.status != "unreachable"

    @property
    def needs_human(self) -> bool:
        return self.status == "unknown"

    @property
    def label(self) -> str:
        if self.status == "reachable":
            return f"reachable ({len(self.evidence)} use(s) found)"
        if self.status == "unknown":
            why = "files could not be parsed" if self.symbols else "no symbol data"
            return f"unknown ({why}; treated as reachable, needs human)"
        basis = "symbol inferred from advisory text; " if self.confidence == "inferred" else ""
        return f"unreachable ({basis}dynamic imports and transitive use are not detected)"


def _hit(qualified: str, symbols: list[str]) -> str | None:
    """Exact or prefix match; also same top package + same last name (submodule re-exports)."""
    q = qualified.split(".")
    for s in symbols:
        sp = s.split(".")
        if qualified == s or qualified.startswith(s + "."):
            return s
        if len(sp) > 1 and q[0] == sp[0] and q[-1] == sp[-1]:
            return s
    return None


def _aliases(tree: ast.AST) -> tuple[dict[str, str], list[tuple[int, str, str, Kind]]]:
    """Map local names to dotted names, plus (line, qualified, module, kind) import records."""
    names: dict[str, str] = {}
    imports: list[tuple[int, str, str, Kind]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                names[a.asname or a.name.split(".")[0]] = (
                    a.name if a.asname else a.name.split(".")[0]
                )
                imports.append((node.lineno, a.name, a.name, "import"))
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            for a in node.names:
                if a.name == "*":
                    imports.append((node.lineno, node.module, node.module, "star-import"))
                else:
                    q = f"{node.module}.{a.name}"
                    names[a.asname or a.name] = q
                    imports.append((node.lineno, q, node.module, "import"))
    return names, imports


def _resolve(node: ast.AST, names: dict[str, str]) -> str | None:
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name) and node.id in names:
        return ".".join([names[node.id], *reversed(parts)])
    return None


def scan_source(file: str, text: str, symbols: list[str]) -> list[Evidence]:
    """Evidence for one file. Raises SyntaxError/ValueError if the text cannot be parsed."""
    tree = ast.parse(text)
    names, imports = _aliases(tree)
    out: list[Evidence] = []
    for line, q, module, kind in imports:
        if kind == "star-import":
            if any(s == module or s.startswith(module + ".") for s in symbols):
                out.append(Evidence(file=file, line=line, kind=kind, name=f"{module}.*"))
        elif _hit(q, symbols):
            out.append(Evidence(file=file, line=line, kind="import", name=q))
    called = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
    inner: set[int] = set()
    for node in ast.walk(tree):  # parents before children, so the outermost chain wins
        if id(node) in inner or not isinstance(node, ast.Attribute | ast.Name):
            continue
        if isinstance(node, ast.Attribute):
            inner.add(id(node.value))
        used = _resolve(node, names)
        if used and _hit(used, symbols):
            kind2: Kind = "call" if id(node) in called else "use"
            out.append(Evidence(file=file, line=node.lineno, kind=kind2, name=used))
    return out


def scan_tree(
    root: Path,
    symbols: list[str] | None,
    confidence: Literal["stated", "inferred"] = "stated",
) -> ReachabilityResult:
    if not symbols:
        return ReachabilityResult(status="unknown")
    evidence: list[Evidence] = []
    unparsed: list[str] = []
    for p in sorted(root.rglob("*.py")):
        rel = p.relative_to(root)
        if any(part in _SKIP_DIRS for part in rel.parts):
            continue
        try:
            evidence += scan_source(rel.as_posix(), p.read_text("utf-8"), symbols)
        except (SyntaxError, ValueError, OSError):
            unparsed.append(rel.as_posix())
    evidence.sort(key=lambda e: (_RANK[e.kind], e.file, e.line))
    status: Status = "reachable" if evidence else ("unknown" if unparsed else "unreachable")
    return ReachabilityResult(
        status=status, evidence=evidence, symbols=symbols, confidence=confidence, unparsed=unparsed
    )
