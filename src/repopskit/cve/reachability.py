"""AST reachability: does the repo import or use an advisory's affected symbols?

Static and name-based: dynamic imports, transitive use by other libraries and name shadowing
are not detected, so `unreachable` is never reported as "safe".
"""

import ast
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

Status = Literal["reachable", "unreachable", "unknown"]
Kind = Literal["call", "use", "import", "star-import", "template-filter", "framework"]

LIMITS = (
    "Limits: dynamic imports (importlib, __import__, eval) and transitive use by other "
    "libraries are not detected; name shadowing is ignored."
)
TEMPLATE_LIMITS = (
    "Dynamic template loading and user-supplied templates are not detected; template filter "
    "usage is found by a conservative regex."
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
_RANK: dict[str, int] = {
    "template-filter": 0,
    "call": 1,
    "use": 2,
    "import": 3,
    "star-import": 4,
    "framework": 5,
}
DEFAULT_TEMPLATE_EXTENSIONS = (".html", ".jinja", ".j2")
_TEMPLATE_DIR = "templates"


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
    templates_scanned: int = 0  # template files read; 0 with template filters => unknown
    context_note: str = ""  # separate informational line (e.g. whether jinja2.sandbox is used)
    precondition: str = ""
    indirect: bool = False  # reachable only through a framework (inferred, not proven)

    @property
    def treated_as_reachable(self) -> bool:
        return self.status != "unreachable"

    @property
    def needs_human(self) -> bool:
        return self.status == "unknown"

    @property
    def label(self) -> str:
        if self.status == "reachable":
            if self.indirect:
                return "reachable (via framework, indirect; inferred, not proven)"
            direct = [e for e in self.evidence if e.kind != "framework"]
            return f"reachable ({len(direct) or len(self.evidence)} use(s) found)"
        if self.status == "unknown":
            why = "files could not be parsed" if self.symbols else "no symbol data"
            if self.symbols and not self.unparsed and self.limits.endswith(TEMPLATE_LIMITS):
                why = "no template files were found to scan"
            return f"unknown ({why}; treated as reachable, needs human)"
        basis = "symbol inferred from advisory text; " if self.confidence == "inferred" else ""
        if self.limits.endswith(TEMPLATE_LIMITS):
            return (
                f"unreachable ({basis}{self.templates_scanned} template file(s) scanned; "
                "dynamic template loading and user-supplied templates are not detected)"
            )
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


def filter_regex(name: str) -> re.Pattern[str]:
    """`|name` as a Jinja filter; a word boundary keeps `|attribute` from matching `attr`.

    Over-matches (e.g. `|attr` inside a JS string in a template) by design: a false
    "reachable" is safer than a missed one."""
    return re.compile(r"\|\s*" + re.escape(name) + r"\b")


def scan_template(file: str, text: str, filters: list[str]) -> list[Evidence]:
    pats = [(f, filter_regex(f)) for f in filters]
    return [
        Evidence(file=file, line=n, kind="template-filter", name=f"|{f}")
        for n, line in enumerate(text.splitlines(), 1)
        for f, pat in pats
        if pat.search(line)
    ]


def _is_template(rel: Path, exts: tuple[str, ...]) -> bool:
    return rel.suffix.lower() in exts or _TEMPLATE_DIR in rel.parts[:-1]


def scan_tree(
    root: Path,
    symbols: list[str] | None,
    confidence: Literal["stated", "inferred"] = "stated",
    *,
    template_filters: list[str] | None = None,
    template_extensions: tuple[str, ...] = DEFAULT_TEMPLATE_EXTENSIONS,
    context_symbols: list[str] | None = None,
    precondition: str = "",
) -> ReachabilityResult:
    """Python files are AST-scanned; with `template_filters`, template files are regex-scanned.

    Status for template-filter advisories: reachable on any evidence; unreachable only if none
    AND at least one template file was scanned; otherwise unknown. `context_symbols` never
    change the status; they only feed a separate informational line."""
    if not symbols:
        return ReachabilityResult(status="unknown")
    filters = template_filters or []
    evidence: list[Evidence] = []
    unparsed: list[str] = []
    templates = 0
    context: list[Evidence] = []
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if any(part in _SKIP_DIRS for part in rel.parts) or not p.is_file():
            continue
        try:
            if p.suffix == ".py":
                text = p.read_text("utf-8")
                evidence += scan_source(rel.as_posix(), text, symbols)
                if context_symbols:
                    context += scan_source(rel.as_posix(), text, context_symbols)
            elif filters and _is_template(rel, template_extensions):
                evidence += scan_template(rel.as_posix(), p.read_text("utf-8"), filters)
                templates += 1
        except (SyntaxError, ValueError, OSError):
            unparsed.append(rel.as_posix())
    evidence.sort(key=lambda e: (_RANK[e.kind], e.file, e.line))
    if evidence:
        status: Status = "reachable"
    elif unparsed or (filters and templates == 0):
        status = "unknown"
    else:
        status = "unreachable"
    note = ""
    if context_symbols:
        note = (
            f"{context_symbols[0]} is used at {context[0].file}:{context[0].line}"
            if context
            else f"{context_symbols[0]} is not used (no import or reference found)"
        )
    return ReachabilityResult(
        status=status,
        evidence=evidence,
        symbols=symbols,
        confidence=confidence,
        unparsed=unparsed,
        limits=f"{LIMITS} {TEMPLATE_LIMITS}" if filters else LIMITS,
        templates_scanned=templates,
        context_note=note,
        precondition=precondition,
    )
