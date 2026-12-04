"""Typer CLI: thin glue that parses args and calls library functions."""

import json
from pathlib import Path
from typing import Annotated

import typer

from repopskit import __version__
from repopskit.config import load_settings
from repopskit.errors import ConfigError

app = typer.Typer(help="RepOpsKit: AI-augmented GitHub repo operations.", no_args_is_help=True)
config_app = typer.Typer(help="Config commands.")
app.add_typer(config_app, name="config")
metrics_app = typer.Typer(help="Metrics commands.")
app.add_typer(metrics_app, name="metrics")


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
