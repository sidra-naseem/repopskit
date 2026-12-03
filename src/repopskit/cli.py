"""Typer CLI: thin glue that parses args and calls library functions."""

from pathlib import Path
from typing import Annotated

import typer

from repopskit import __version__
from repopskit.config import load_settings
from repopskit.errors import ConfigError

app = typer.Typer(help="RepOpsKit: AI-augmented GitHub repo operations.", no_args_is_help=True)
config_app = typer.Typer(help="Config commands.")
app.add_typer(config_app, name="config")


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
