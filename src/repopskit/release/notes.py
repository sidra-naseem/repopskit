"""Release notes: deterministic template, plus an optional LLM summary."""

from datetime import date
from pathlib import Path

from repopskit.errors import LLMError
from repopskit.llm.client import LLMClient
from repopskit.release.commits import ParsedCommit

_PROMPT = Path(__file__).resolve().parents[1] / "llm" / "prompts" / "release_summary.md"


def _line(c: ParsedCommit) -> str:
    scope = f"{c.scope}: " if c.scope else ""
    return f"- {scope}{c.description} ({c.sha[:7]})"


def render_notes(
    version: str, day: date, commits: list[ParsedCommit], summary: str | None = None
) -> str:
    conv = [c for c in commits if c.kind == "conventional"]
    out = [f"## v{version} - {day.isoformat()}", ""]
    if summary:
        out += ["### Summary", summary, ""]
    breaking: list[str] = []
    for c in conv:
        if c.breaking:
            breaking.append(_line(c))
            if c.breaking_note:
                breaking.append(f"  - {c.breaking_note}")
    sections = [
        ("Breaking changes", breaking),
        ("Features", [_line(c) for c in conv if c.type == "feat"]),
        ("Fixes", [_line(c) for c in conv if c.type in ("fix", "perf")]),
    ]
    other = sum(1 for c in commits if c.kind == "non_conventional")
    if other:
        sections.append(
            ("Other changes", [f"- {other} non-conventional commit(s) not categorised"])
        )
    for title, lines in sections:
        if lines:
            out += [f"### {title}", *lines, ""]
    return "\n".join(out)


def summarize(commits: list[ParsedCommit], llm: LLMClient, *, max_tokens: int) -> str | None:
    """Optional summary. Commit text is untrusted: delimited in the user message only."""
    subjects = "\n".join(
        f"- {c.type}: {c.description}".replace("<", "(").replace(">", ")")
        for c in commits
        if c.kind == "conventional"
    )
    user = f"<commits>\n{subjects}\n</commits>"
    try:
        text = llm.complete(_PROMPT.read_text("utf-8"), user, max_tokens=max_tokens).strip()
    except LLMError:
        return None
    return text or None
