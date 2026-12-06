"""Settings model and loader for repopskit.yml (unknown keys are errors)."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError

from repopskit.errors import ConfigError

Severity = Literal["low", "medium", "high", "critical"]
Bump = Literal["patch", "minor", "major"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LLMSettings(_Strict):
    enabled: bool = True
    model: str = "claude-sonnet-5-5"
    max_tokens: int = 800
    monthly_budget_usd: float = 5.0
    # USD per million tokens, from the provider's price page. No default on purpose: unset
    # prices make a real call fail closed rather than guess.  TODO(verify) before --live.
    input_usd_per_mtok: float | None = None
    output_usd_per_mtok: float | None = None


class ReleaseSettings(_Strict):
    pre_1_0_breaking_bumps_minor: bool = True
    risky_if_files_changed_over: int = 40
    critical_paths: list[str] = ["src/", "app/"]
    require_human_approval: bool = True


class AutoMergeSettings(_Strict):
    enabled: bool = False
    max_risk_score: int = 20
    allowed_bumps: list[Bump] = ["patch"]
    require_green_ci: bool = True
    exclude: list[str] = []


class DependencySettings(_Strict):
    group_by: Literal["ecosystem_and_semver"] = "ecosystem_and_semver"
    auto_merge: AutoMergeSettings = AutoMergeSettings()


class CveSettings(_Strict):
    min_severity: Severity = "medium"
    reachability: bool = True
    template_extensions: list[str] = [".html", ".jinja", ".j2"]  # scanned for template filters
    sla_days: dict[Severity, int] = {"critical": 2, "high": 7, "medium": 30, "low": 90}


class AnomalySettings(_Strict):
    method: Literal["rolling_mad"] = "rolling_mad"
    window_runs: int = 20
    threshold: float = 3.5  # robust z-score (Iglewicz-Hoaglin convention)
    min_history: int = 8  # runs needed before a job can be scored
    sustained_runs: int = 3  # consecutive flagged runs that make a slowdown, not a spike


class MetricsSettings(_Strict):
    window_days: int = 30
    db_path: str = "out/repopskit.db"
    default_branch: str = "main"
    failure_release_pattern: str = "hotfix|revert"
    failure_window_days: int = 7
    anomaly: AnomalySettings = AnomalySettings()


class FlakySettings(_Strict):
    min_runs: int = 5
    quarantine_threshold: float = 0.6  # classifier probability at or above which a test is flagged
    attempt_minutes: float = 2.0  # assumed cost of one CI attempt, to rank by wasted minutes
    seed: int = 42
    train_fraction: float = 0.6  # first share of commits (by run id) used for training


class TriageSettings(_Strict):
    rules_path: str = "data/triage_rules.yml"
    rule_tail_chars: int = 6000  # rules look only at the end of a log, where the cause usually is
    llm_max_log_chars: int = 3000  # tail of the (redacted) log sent to the LLM


class FrictionSettings(_Strict):
    stale_pr_hours: int = 48
    retry_rate_threshold: float = 0.2
    max_issues_per_run: int = 3
    min_runs: int = 5  # executions needed before a rate or median is trusted
    slow_job_minutes: float = 10.0  # median job duration; assumption, tune per repo
    long_queue_minutes: float = 5.0  # median wait between run creation and start; assumption


class TrafficSettings(_Strict):
    # First matching prefix wins per file; a PR gets every distinct label its files earn.
    path_labels: dict[str, str] = {
        "app/": "area:app",
        "src/": "area:app",
        "tests/": "area:tests",
        ".github/": "area:ci",
        "docs/": "area:docs",
        "requirements": "area:deps",
    }
    size_small_lines: int = 50  # additions + deletions
    size_large_lines: int = 400
    bot_spam_open_limit: int = 3  # more open PRs than this from one bot is spam
    batch_min_prs: int = 3  # distinct bot PRs on the same files before suggesting a batch


class AuditSettings(_Strict):
    path: str = "out/audit.jsonl"


class Settings(_Strict):
    """Root config. Default mode is dry-run: nothing writes to GitHub unless set to apply."""

    version: Literal[1] = 1
    mode: Literal["dry-run", "apply"] = "dry-run"
    repo: str
    llm: LLMSettings = LLMSettings()
    release: ReleaseSettings = ReleaseSettings()
    dependencies: DependencySettings = DependencySettings()
    cve: CveSettings = CveSettings()
    metrics: MetricsSettings = MetricsSettings()
    flaky: FlakySettings = FlakySettings()
    triage: TriageSettings = TriageSettings()
    friction: FrictionSettings = FrictionSettings()
    traffic: TrafficSettings = TrafficSettings()
    audit: AuditSettings = AuditSettings()


def load_settings(path: Path) -> Settings:
    """Load and validate a config file; raise ConfigError with a readable message."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as e:
        raise ConfigError(f"config file not found: {path}") from e
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise ConfigError(f"invalid YAML in {path}: {e}") from e
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: top level must be a mapping")
    try:
        return Settings.model_validate(data)
    except ValidationError as e:
        lines = [f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors()]
        raise ConfigError(f"{path}: " + "; ".join(lines)) from e
