"""Release risk flags: pure, threshold and paths come from config."""

from pydantic import BaseModel

from repopskit.config import ReleaseSettings
from repopskit.release.commits import ParsedCommit


class RiskFlag(BaseModel):
    code: str
    detail: str


def _is_test(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return path.startswith("tests/") or name.startswith("test_") or name.endswith("_test.py")


def risk_flags(commits: list[ParsedCommit], cfg: ReleaseSettings) -> list[RiskFlag]:
    files = sorted({f for c in commits for f in c.files})
    flags: list[RiskFlag] = []
    if len(files) > cfg.risky_if_files_changed_over:
        flags.append(
            RiskFlag(
                code="many_files",
                detail=f"{len(files)} files changed (limit {cfg.risky_if_files_changed_over})",
            )
        )
    critical = [f for f in files if any(f.startswith(p) for p in cfg.critical_paths)]
    if critical:
        flags.append(RiskFlag(code="critical_path", detail=f"{len(critical)} critical file(s)"))
    source = [f for f in files if f.endswith(".py") and not _is_test(f)]
    if source and not any(_is_test(f) for f in files):
        flags.append(RiskFlag(code="no_tests_changed", detail="source changed, no test changed"))
    return flags
