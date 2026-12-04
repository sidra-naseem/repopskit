"""Typer CLI: thin glue that parses args and calls library functions."""

import json
from pathlib import Path
from typing import Annotated

import typer

from repopskit import __version__
from repopskit.config import load_settings
from repopskit.errors import ConfigError, VersionError

app = typer.Typer(help="RepOpsKit: AI-augmented GitHub repo operations.", no_args_is_help=True)
config_app = typer.Typer(help="Config commands.")
app.add_typer(config_app, name="config")
metrics_app = typer.Typer(help="Metrics commands.")
app.add_typer(metrics_app, name="metrics")
release_app = typer.Typer(help="Release commands (dry-run by default).")
app.add_typer(release_app, name="release")


@app.command()
def version() -> None:
    """Print the RepOpsKit version."""
    typer.echo(__version__)


@config_app.command("validate")
def config_validate(path: Annotated[Path, typer.Argument()] = Path("repopskit.yml")) -> None:
    """Validate a repopskit.yml file."""
    try:
        load_settings(path)
    except ConfigError as e:
        typer.echo(f"ERROR: {e}", err=True)
        raise typer.Exit(1) from e
    typer.echo(f"OK: {path}")


ConfigOpt = Annotated[Path, typer.Option("--config", help="Path to repopskit.yml.")]


def _settings(path: Path):  # type: ignore[no-untyped-def]
    try:
        return load_settings(path)
    except ConfigError as e:
        typer.echo(f"ERROR: {e}", err=True)
        raise typer.Exit(1) from e


@metrics_app.command("ingest")
def metrics_ingest(
    config: ConfigOpt = Path("repopskit.yml"),
    fixtures: Annotated[Path | None, typer.Option(help="Read recorded responses from DIR.")] = None,
    live: Annotated[
        bool, typer.Option("--live", help="Call the GitHub API (needs GITHUB_TOKEN).")
    ] = False,
    releases: Annotated[Path | None, typer.Option(help="JSON list of {tag, created_at}.")] = None,
) -> None:
    """Ingest runs, jobs, PRs and reviews into SQLite. Idempotent; reads only from GitHub."""
    from repopskit.github import FixtureClient, LiveClient
    from repopskit.store import ReleaseIn, ingest_github, ingest_releases, open_session

    cfg = _settings(config)
    if (fixtures is None) == (not live):
        typer.echo("ERROR: give exactly one of --fixtures DIR or --live", err=True)
        raise typer.Exit(2)
    client = FixtureClient(fixtures) if fixtures else LiveClient(cfg.repo)
    with open_session(cfg.metrics.db_path) as s:
        counts = ingest_github(s, cfg.repo, client)
        if releases:
            items = [ReleaseIn.model_validate(x) for x in json.loads(releases.read_text("utf-8"))]
            counts["releases"] = ingest_releases(s, cfg.repo, items)
    typer.echo(json.dumps(counts))


@metrics_app.command("report")
def metrics_report(config: ConfigOpt = Path("repopskit.yml")) -> None:
    """Print the DORA, PR and CI metrics report as JSON."""
    from repopskit.clock import SystemClock
    from repopskit.metrics.report import build_report
    from repopskit.store import open_session

    cfg = _settings(config)
    now = SystemClock().now().replace(tzinfo=None)
    with open_session(cfg.metrics.db_path) as s:
        report = build_report(s, cfg.metrics, now, cfg.friction.stale_pr_hours)
    typer.echo(json.dumps(report, indent=2))


def _release_plan(config: Path, commits: Path | None, repo_path: Path | None, current: str | None):  # type: ignore[no-untyped-def]
    from repopskit.audit import AuditLog
    from repopskit.clock import SystemClock
    from repopskit.release.commits import parse_commit
    from repopskit.release.flow import plan_release
    from repopskit.release.gitlog import read_git_commits

    cfg = _settings(config)
    if (commits is None) == (repo_path is None):
        typer.echo("ERROR: give exactly one of --commits FILE or --repo-path DIR", err=True)
        raise typer.Exit(2)
    if commits is not None:
        if current is None:
            typer.echo("ERROR: --commits needs --current-version", err=True)
            raise typer.Exit(2)
        try:
            items = json.loads(commits.read_text("utf-8"))
            parsed = [parse_commit(x["sha"], x["message"], x.get("files", [])) for x in items]
        except (OSError, ValueError, KeyError, TypeError) as e:
            typer.echo(f"ERROR: bad --commits file: {e!r}", err=True)
            raise typer.Exit(2) from e
        version = current
    else:
        assert repo_path is not None
        version, parsed = read_git_commits(repo_path)
        version = current or version
    clock = SystemClock()
    audit = AuditLog(Path(cfg.audit.path), clock)
    try:
        return cfg, audit, plan_release(parsed, version, cfg, clock, audit)
    except VersionError as e:
        typer.echo(f"ERROR: {e}", err=True)
        raise typer.Exit(2) from e


CommitsOpt = Annotated[Path | None, typer.Option(help="JSON list of {sha, message, files}.")]
RepoOpt = Annotated[Path | None, typer.Option(help="Local git checkout; commits since last tag.")]
VersionOpt = Annotated[str | None, typer.Option(help="Override the current version.")]


@release_app.command("plan")
def release_plan(
    config: ConfigOpt = Path("repopskit.yml"),
    commits: CommitsOpt = None,
    repo_path: RepoOpt = None,
    current_version: VersionOpt = None,
) -> None:
    """Show the next version, notes and risk flags. Writes nothing but the audit log."""
    _, _, plan = _release_plan(config, commits, repo_path, current_version)
    if plan.next_version is None:
        typer.echo(f"No release: no releasable commits ({plan.commit_count} examined).")
    else:
        typer.echo(f"{plan.current_version} -> {plan.next_version} ({plan.bump})")
        typer.echo("risk: " + (", ".join(f.code for f in plan.risk) or "none"))
        typer.echo(plan.notes)
    if plan.non_conventional:
        typer.echo(f"non-conventional commits: {', '.join(s[:7] for s in plan.non_conventional)}")


@release_app.command("prepare")
def release_prepare(
    config: ConfigOpt = Path("repopskit.yml"),
    commits: CommitsOpt = None,
    repo_path: RepoOpt = None,
    current_version: VersionOpt = None,
) -> None:
    """Prepare the release PR. Dry-run: prints the draft PR and audits it."""
    from repopskit.release.flow import prepare_release

    cfg, audit, plan = _release_plan(config, commits, repo_path, current_version)
    try:
        pr = prepare_release(plan, cfg, audit)
    except ConfigError as e:
        typer.echo(f"ERROR: {e}", err=True)
        raise typer.Exit(1) from e
    if pr is None:
        typer.echo("Nothing to release.")
        return
    typer.echo(f"[{cfg.mode}] draft PR into {pr.base}: {pr.title}\n\n{pr.body}")
