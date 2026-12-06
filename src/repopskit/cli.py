"""Typer CLI: thin glue that parses args and calls library functions."""

import json
from datetime import datetime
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
deps_app = typer.Typer(help="Dependency commands (dry-run by default).")
app.add_typer(deps_app, name="deps")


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
    history: Annotated[
        Path | None, typer.Option(help="Read a gen_history.py output directory.")
    ] = None,
    live: Annotated[
        bool, typer.Option("--live", help="Call the GitHub API (needs GITHUB_TOKEN).")
    ] = False,
    releases: Annotated[Path | None, typer.Option(help="JSON list of {tag, created_at}.")] = None,
) -> None:
    """Ingest runs, jobs, PRs and reviews into SQLite. Idempotent; reads only from GitHub."""
    from repopskit.errors import RepOpsKitError
    from repopskit.github import FixtureClient, HistoryClient, LiveClient
    from repopskit.store import ReleaseIn, ingest_github, ingest_releases, open_session

    cfg = _settings(config)
    if sum([fixtures is not None, history is not None, live]) != 1:
        typer.echo("ERROR: give exactly one of --fixtures DIR, --history DIR or --live", err=True)
        raise typer.Exit(2)
    client = (
        FixtureClient(fixtures)
        if fixtures
        else HistoryClient(history)
        if history
        else LiveClient(cfg.repo)
    )
    try:
        with open_session(cfg.metrics.db_path) as s:
            counts = ingest_github(s, cfg.repo, client)
            if releases:
                items = [
                    ReleaseIn.model_validate(x) for x in json.loads(releases.read_text("utf-8"))
                ]
                counts["releases"] = ingest_releases(s, cfg.repo, items)
    except RepOpsKitError as e:
        typer.echo(f"ERROR: {e}", err=True)
        raise typer.Exit(2) from e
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


ReqOpt = Annotated[Path, typer.Option(help="requirements.txt to read.")]
PyPIFixOpt = Annotated[
    Path | None, typer.Option("--fixtures", help="Read PyPI responses from DIR/<name>.json.")
]
PyPILiveOpt = Annotated[bool, typer.Option("--live", help="Call the PyPI API (read-only GETs).")]


def _deps_scan(config: Path, requirements: Path, fixtures: Path | None, live: bool):  # type: ignore[no-untyped-def]
    from repopskit.audit import AuditLog
    from repopskit.clock import SystemClock
    from repopskit.deps.flow import record_scan, scan_updates
    from repopskit.deps.parser import parse_requirements
    from repopskit.deps.pypi import FixturePyPIClient, HttpPyPIClient
    from repopskit.errors import PyPIError

    cfg = _settings(config)
    if (fixtures is None) == (not live):
        typer.echo("ERROR: give exactly one of --fixtures DIR or --live", err=True)
        raise typer.Exit(2)
    try:
        parsed = parse_requirements(requirements.read_text("utf-8"))
    except OSError as e:
        typer.echo(f"ERROR: cannot read {requirements}: {e}", err=True)
        raise typer.Exit(2) from e
    client = HttpPyPIClient() if live else FixturePyPIClient(fixtures)  # type: ignore[arg-type]
    try:
        scan = scan_updates(parsed, client)
    except PyPIError as e:
        typer.echo(f"ERROR: {e}", err=True)
        raise typer.Exit(2) from e
    audit = AuditLog(Path(cfg.audit.path), SystemClock())
    record_scan(scan, cfg, audit)
    return cfg, audit, scan


def _echo_scan(scan) -> None:  # type: ignore[no-untyped-def]
    for c in scan.candidates:
        typer.echo(f"{c.name} {c.current} -> {c.target} ({c.bump})")
    if scan.up_to_date:
        typer.echo(f"up to date: {', '.join(scan.up_to_date)}")
    if scan.no_data:
        typer.echo(f"no PyPI data: {', '.join(scan.no_data)}")
    for e in scan.errors:
        typer.echo(f"error: {e}")
    for u in scan.unsupported:
        typer.echo(f"unsupported: line {u.line}: {u.text} ({u.reason})")


@deps_app.command("scan")
def deps_scan(
    requirements: ReqOpt,
    config: ConfigOpt = Path("repopskit.yml"),
    fixtures: PyPIFixOpt = None,
    live: PyPILiveOpt = False,
) -> None:
    """List available updates for == pins. Reads only."""
    _, _, scan = _deps_scan(config, requirements, fixtures, live)
    _echo_scan(scan)


@deps_app.command("plan")
def deps_plan(
    requirements: ReqOpt,
    config: ConfigOpt = Path("repopskit.yml"),
    fixtures: PyPIFixOpt = None,
    live: PyPILiveOpt = False,
    signals: Annotated[
        Path | None, typer.Option(help="JSON {pkg: {changelog, ci, fixes_advisory}}.")
    ] = None,
) -> None:
    """Score and group updates; dry-run prints draft PRs and audits each action."""
    from repopskit.clock import SystemClock
    from repopskit.deps.flow import load_signals, plan_updates

    cfg, audit, scan = _deps_scan(config, requirements, fixtures, live)
    try:
        sig = load_signals(signals) if signals else {}
        plan = plan_updates(scan, sig, cfg, SystemClock(), audit)
    except ConfigError as e:
        typer.echo(f"ERROR: {e}", err=True)
        raise typer.Exit(2) from e
    _echo_scan(scan)
    for pr in plan.prs:
        typer.echo(f"\n[{pr.group}] {pr.title} (draft, dry-run: nothing sent)")
        for u in plan.updates:
            if u.name in pr.packages:
                why = "; ".join(u.auto_merge.reasons) or "all checks pass"
                typer.echo(f"  {u.name} {u.current} -> {u.target} risk {u.risk.score} | {why}")


cve_app = typer.Typer(help="CVE commands (dry-run by default).")
app.add_typer(cve_app, name="cve")
OsvFixOpt = Annotated[
    Path | None, typer.Option("--fixtures", help="Read OSV advisories from DIR/*.json.")
]
OsvLiveOpt = Annotated[bool, typer.Option("--live", help="Call api.osv.dev (read-only).")]
SymbolsOpt = Annotated[Path, typer.Option(help="Curated advisory -> symbols file.")]
SrcOpt = Annotated[
    Path | None, typer.Option(help="Source tree to scan (default: requirements dir).")
]


def _cve_scan(  # type: ignore[no-untyped-def]
    config: Path, requirements: Path, fixtures: Path | None, live: bool, symbols: Path,
    source: Path | None,
):  # fmt: skip
    from repopskit.audit import AuditLog
    from repopskit.clock import SystemClock
    from repopskit.cve.flow import record_scan, scan_vulns
    from repopskit.cve.framework import load_framework_implied
    from repopskit.cve.osv import FixtureOsvClient, HttpOsvClient
    from repopskit.cve.symbols import load_symbols
    from repopskit.deps.parser import parse_requirements

    cfg = _settings(config)
    if (fixtures is None) == (not live):
        typer.echo("ERROR: give exactly one of --fixtures DIR or --live", err=True)
        raise typer.Exit(2)
    try:
        parsed = parse_requirements(requirements.read_text("utf-8"))
        syms = load_symbols(symbols)
        implied = load_framework_implied(symbols.parent / "framework_implied.yml")
    except (OSError, ConfigError) as e:
        typer.echo(f"ERROR: {e}", err=True)
        raise typer.Exit(2) from e
    client = HttpOsvClient() if live else FixtureOsvClient(fixtures)  # type: ignore[arg-type]
    scan = scan_vulns(
        parsed, client, syms, source or requirements.resolve().parent, cfg, requirements.name,
        framework=implied,
    )  # fmt: skip
    audit = AuditLog(Path(cfg.audit.path), SystemClock())
    record_scan(scan, cfg, audit)
    return cfg, audit, scan


def _echo_cve(scan) -> None:  # type: ignore[no-untyped-def]
    for f in scan.findings:
        cvss = f" {f.cvss}" if f.cvss else ""
        typer.echo(
            f"{f.package} {f.pinned} {f.advisory_id} severity={f.severity}{cvss} "
            f"fix={f.fixed_version or 'none listed'}"
        )
        typer.echo(f"  reachability: {f.reachability.label}")
        for e in f.reachability.evidence[:3]:
            typer.echo(f"    {e.file}:{e.line} {e.kind} {e.name}")
        if f.reachability.needs_human:
            typer.echo("  needs human review")
        typer.echo(f"  {f.impact}")
    if not scan.findings:
        typer.echo("no known vulnerabilities for the pinned versions")
    for e in scan.errors:
        typer.echo(f"error: {e}")
    for u in scan.unsupported:
        typer.echo(f"unsupported: line {u.line}: {u.text} ({u.reason})")
    typer.echo("Limits: " + (scan.findings[0].reachability.limits[8:] if scan.findings else "-"))


@cve_app.command("scan")
def cve_scan(
    requirements: ReqOpt,
    config: ConfigOpt = Path("repopskit.yml"),
    fixtures: OsvFixOpt = None,
    live: OsvLiveOpt = False,
    symbols: SymbolsOpt = Path("data/vuln_symbols.yml"),
    source: SrcOpt = None,
) -> None:
    """Find known vulnerabilities in == pins and check reachability. Reads only."""
    _, _, scan = _cve_scan(config, requirements, fixtures, live, symbols, source)
    _echo_cve(scan)


@cve_app.command("plan")
def cve_plan(
    requirements: ReqOpt,
    config: ConfigOpt = Path("repopskit.yml"),
    fixtures: OsvFixOpt = None,
    live: OsvLiveOpt = False,
    symbols: SymbolsOpt = Path("data/vuln_symbols.yml"),
    source: SrcOpt = None,
) -> None:
    """Dry-run fix PRs: lowest fixed version >= pinned. Audits each action."""
    from repopskit.cve.flow import plan_fixes

    cfg, audit, scan = _cve_scan(config, requirements, fixtures, live, symbols, source)
    try:
        plan = plan_fixes(scan, cfg, audit)
    except ConfigError as e:
        typer.echo(f"ERROR: {e}", err=True)
        raise typer.Exit(2) from e
    _echo_cve(scan)
    for pr in plan.prs:
        typer.echo(f"\n{pr.title} (draft, dry-run: nothing sent)\n{pr.body}")
    for s in plan.skipped:
        typer.echo(f"skipped {s.advisory_id} ({s.package}): {s.reason}")


@cve_app.command("report")
def cve_report(
    records: Annotated[
        Path, typer.Option(help="JSON list of {id, package, severity, detected_at, fixed_at}.")
    ],
    config: ConfigOpt = Path("repopskit.yml"),
) -> None:
    """MTTR and SLA breaches from a records file, using cve.sla_days."""
    from repopskit.clock import SystemClock
    from repopskit.cve.report import build_report, load_records

    cfg = _settings(config)
    try:
        rep = build_report(load_records(records), cfg.cve.sla_days, SystemClock().now())
    except ConfigError as e:
        typer.echo(f"ERROR: {e}", err=True)
        raise typer.Exit(2) from e
    for sev, st in sorted(rep.by_severity.items()):
        mttr = "n/a" if st.mttr_days is None else f"{st.mttr_days:.1f}d"
        typer.echo(f"{sev}: open={st.open} closed={st.closed} mttr={mttr}")
    overall = "n/a" if rep.overall_mttr_days is None else f"{rep.overall_mttr_days:.1f}d"
    typer.echo(f"overall MTTR: {overall}")
    for b in rep.breaches:
        state = "open" if b.open else "closed late"
        typer.echo(
            f"SLA breach: {b.id} {b.package} {b.severity} {state} "
            f"+{b.days_over:.1f}d over {b.sla_days}d"
        )
    for n in rep.notes:
        typer.echo(f"note: {n}")


ml_app = typer.Typer(help="ML commands (deterministic; no network).")
app.add_typer(ml_app, name="ml")
FixturesDirOpt = Annotated[Path, typer.Option("--fixtures", help="Generated history directory.")]


@ml_app.command("flaky")
def ml_flaky(
    fixtures: FixturesDirOpt,
    config: ConfigOpt = Path("repopskit.yml"),
    truth: Annotated[
        Path | None, typer.Option(help="planted_problems.json: also print the P4 evaluation.")
    ] = None,
) -> None:
    """Rank flaky tests by wasted CI minutes (rule + seeded classifier) from test_results.json.

    Ingests the file into metrics.db_path and analyses every test_results row in that DB, so use a
    scratch db_path if it already holds other data.
    """
    from repopskit.errors import MLError
    from repopskit.ml.evaluate import evaluate_flaky
    from repopskit.ml.flaky import analyze
    from repopskit.ml.load import flaky_truth, load_records, load_test_results_file
    from repopskit.ml.report import format_flaky, format_flaky_eval
    from repopskit.store import ingest_test_results, open_session

    cfg = _settings(config)
    try:
        rows = load_test_results_file(fixtures / "test_results.json")
        with open_session(cfg.metrics.db_path) as s:
            ingest_test_results(s, rows)
            records = load_records(s)
        lines = format_flaky(analyze(records, cfg.flaky), cfg.flaky, synthetic=True)
        if truth is not None:
            ev = evaluate_flaky(records, flaky_truth(truth), cfg.flaky)
            lines += format_flaky_eval(ev, synthetic=True)
    except MLError as e:
        typer.echo(f"ERROR: {e}", err=True)
        raise typer.Exit(2) from e
    for line in lines:
        typer.echo(line)


@ml_app.command("anomaly")
def ml_anomaly(
    fixtures: FixturesDirOpt,
    config: ConfigOpt = Path("repopskit.yml"),
    evaluate: Annotated[
        bool, typer.Option("--eval", help="Also score against P10 in DIR/ground_truth.json.")
    ] = False,
) -> None:
    """Flag job durations far above their rolling median (robust z-score) in the `build` runs."""
    from repopskit.errors import MLError
    from repopskit.ml.anomaly import detect
    from repopskit.ml.evaluate import evaluate_anomaly
    from repopskit.ml.load import load_job_samples, p10_truth
    from repopskit.ml.report import format_anomaly, format_anomaly_eval

    cfg = _settings(config)
    try:
        samples = load_job_samples(fixtures / "build_runs.json", fixtures / "build_jobs.json")
        scored = detect(samples, cfg.metrics.anomaly)
        lines = format_anomaly(scored, synthetic=True)
        if evaluate:
            t = p10_truth(fixtures / "ground_truth.json")
            ev = evaluate_anomaly(
                scored, t["workflow"], t["job"], set(t["slow_run_ids"]), int(t["spike_run_id"])
            )
            lines += format_anomaly_eval(ev, synthetic=True)
    except MLError as e:
        typer.echo(f"ERROR: {e}", err=True)
        raise typer.Exit(2) from e
    for line in lines:
        typer.echo(line)


def _log_files(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for p in paths:
        if p.is_dir():
            files += sorted(f for f in p.iterdir() if f.is_file() and f.suffix in {".log", ".txt"})
        else:
            files.append(p)
    return files


@ml_app.command("triage")
def ml_triage(
    logs: Annotated[list[Path], typer.Argument(help="CI log files or directories of .log/.txt.")],
    config: ConfigOpt = Path("repopskit.yml"),
    rules: Annotated[
        Path | None, typer.Option(help="Rule table (default: triage.rules_path).")
    ] = None,
    live: Annotated[
        bool, typer.Option("--live", help="Let the LLM decide logs the rules cannot (billed).")
    ] = False,
) -> None:
    """Classify CI failure logs by rules, then cluster them. --live adds the real LLM stage."""
    from repopskit.clock import SystemClock
    from repopskit.errors import LLMError, MLError
    from repopskit.llm.anthropic_client import AnthropicClient
    from repopskit.llm.wrapper import AuditedLLM
    from repopskit.ml.triage import load_rules, triage
    from repopskit.ml.triage_cluster import cluster_logs
    from repopskit.store import open_session

    cfg = _settings(config)
    session = open_session(cfg.metrics.db_path) if live else None
    try:
        rule_table = load_rules(rules or Path(cfg.triage.rules_path))
        llm = None
        if session is not None:
            llm = AuditedLLM(AnthropicClient(cfg.llm.model), session, SystemClock(), cfg.llm)
        texts: list[tuple[str, str]] = []
        for path in _log_files(logs):
            texts.append((str(path), path.read_text(encoding="utf-8", errors="replace")))
        verdicts: dict[str, str] = {}
        for name, text in texts:
            res = triage(text, llm, cfg.triage, rule_table)
            verdicts[name] = res.category
            typer.echo(f"{name}: {res.category} ({res.source})")
        if texts:
            typer.echo("clusters (count, category, example):")
            for c in cluster_logs(texts):
                typer.echo(f"  {c.count}  {verdicts[c.example]}  {c.example}  [{c.key}]")
    except (LLMError, MLError, OSError) as e:
        typer.echo(f"ERROR: {e}", err=True)
        raise typer.Exit(2) from e
    finally:
        if session is not None:
            session.close()


@ml_app.command("eval")
def ml_eval(
    fixtures: FixturesDirOpt,
    truth: Annotated[Path, typer.Option(help="planted_problems.json (P4 test ids).")],
    logs: Annotated[Path, typer.Option(help="labelled.json (dev/test split of logs).")],
    config: ConfigOpt = Path("repopskit.yml"),
    out: Annotated[Path, typer.Option(help="Markdown report path (inside the repo).")] = Path(
        "out/eval.md"
    ),
    repo_root: Annotated[Path, typer.Option(help="Report must stay inside this directory.")] = Path(
        "."
    ),
) -> None:
    """Write out/eval.md: flaky, anomaly and triage evaluation, measured numbers only."""
    from repopskit.clock import SystemClock
    from repopskit.errors import MLError
    from repopskit.llm.fake import FakeLLM
    from repopskit.llm.wrapper import AuditedLLM
    from repopskit.ml.anomaly import detect
    from repopskit.ml.evaluate import evaluate_anomaly, evaluate_flaky
    from repopskit.ml.load import (
        flaky_truth,
        load_job_samples,
        load_records,
        load_test_results_file,
        p10_truth,
    )
    from repopskit.ml.report import format_eval_markdown
    from repopskit.ml.triage import load_rules
    from repopskit.ml.triage_eval import evaluate_triage, load_labelled
    from repopskit.store import ingest_test_results, open_session

    cfg = _settings(config)
    root = repo_root.resolve()
    target = (out if out.is_absolute() else root / out).resolve()
    if target == root or root not in target.parents:
        typer.echo(f"ERROR: {target} is not a file inside {root}", err=True)
        raise typer.Exit(2)
    try:
        with open_session(cfg.metrics.db_path) as s:
            ingest_test_results(s, load_test_results_file(fixtures / "test_results.json"))
            records = load_records(s)
        flaky_ev = evaluate_flaky(records, flaky_truth(truth), cfg.flaky)
        scored = detect(
            load_job_samples(fixtures / "build_runs.json", fixtures / "build_jobs.json"),
            cfg.metrics.anomaly,
        )
        t = p10_truth(fixtures / "ground_truth.json")
        anomaly_ev = evaluate_anomaly(
            scored, t["workflow"], t["job"], set(t["slow_run_ids"]), int(t["spike_run_id"])
        )
        labelled = load_labelled(logs)
        rule_table = load_rules(Path(cfg.triage.rules_path))
        with open_session(":memory:") as ts:  # stand-in: always unknown; no real model is called
            stub = AuditedLLM(
                FakeLLM(['{"category": "unknown"}'] * len(labelled.logs)),
                ts,
                SystemClock(),
                cfg.llm.model_copy(update={"input_usd_per_mtok": 0.0, "output_usd_per_mtok": 0.0}),
            )
            triage_dev = evaluate_triage(labelled, "dev", rule_table, cfg.triage, stub)
            triage_test = evaluate_triage(labelled, "test", rule_table, cfg.triage, stub)
    except MLError as e:
        typer.echo(f"ERROR: {e}", err=True)
        raise typer.Exit(2) from e
    settings = {
        "seed": cfg.flaky.seed,
        "train_fraction": cfg.flaky.train_fraction,
        "threshold": cfg.flaky.quarantine_threshold,
        "anomaly_threshold": cfg.metrics.anomaly.threshold,
        "window_runs": cfg.metrics.anomaly.window_runs,
    }
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            format_eval_markdown(flaky_ev, anomaly_ev, triage_dev, triage_test, settings),
            encoding="utf-8",
            newline="\n",
        )
    except OSError as e:
        typer.echo(f"ERROR: cannot write {target}: {e}", err=True)
        raise typer.Exit(2) from e
    typer.echo(f"wrote {out}")


friction_app = typer.Typer(help="Friction miner (dry-run only).")
app.add_typer(friction_app, name="friction")
traffic_app = typer.Typer(help="PR traffic controller (plans only).")
app.add_typer(traffic_app, name="traffic")
HistoryOpt = Annotated[Path, typer.Option("--fixtures", help="Generated history directory.")]
NowOpt = Annotated[
    str | None, typer.Option("--now", help="ISO time to measure ages from (default: clock).")
]


def _load_history(fixtures: Path):  # type: ignore[no-untyped-def]
    from repopskit.errors import FrictionError
    from repopskit.friction.load import load_history

    try:
        return load_history(fixtures)
    except FrictionError as e:
        typer.echo(f"ERROR: {e}", err=True)
        raise typer.Exit(2) from e


def _now(now: str | None) -> datetime:
    from repopskit.clock import SystemClock

    if now is None:
        return SystemClock().now()
    try:
        parsed = datetime.fromisoformat(now)
        if parsed.tzinfo is None:
            raise ValueError("needs a UTC offset, e.g. 2026-12-01T12:00:00+00:00")
        return parsed
    except ValueError as e:
        typer.echo(f"ERROR: bad --now: {e}", err=True)
        raise typer.Exit(2) from e


@friction_app.command("scan")
def friction_scan(
    fixtures: HistoryOpt, config: ConfigOpt = Path("repopskit.yml"), now: NowOpt = None
) -> None:
    """Print friction findings with their numeric evidence and ids. Writes nothing."""
    from repopskit.friction.miner import mine

    cfg = _settings(config)
    for f in mine(_load_history(fixtures), cfg.friction, _now(now)):
        ev = " ".join(f"{k}={v}" for k, v in f.evidence.items())
        typer.echo(f"[{f.severity}] {f.kind} {f.key} ids={list(f.ids)} {ev}")
        typer.echo(f"    fix: {f.proposed_fix}")


@friction_app.command("issues")
def friction_issues(
    fixtures: HistoryOpt,
    config: ConfigOpt = Path("repopskit.yml"),
    now: NowOpt = None,
    existing: Annotated[
        Path | None, typer.Option(help="JSON list of open issues ({body}) to dedupe against.")
    ] = None,
) -> None:
    """Plan issues for the findings (dry-run: prints and audits, creates nothing)."""
    from repopskit.audit import AuditLog
    from repopskit.clock import SystemClock
    from repopskit.friction.issues import existing_markers, plan_issues
    from repopskit.friction.miner import mine

    cfg = _settings(config)
    if cfg.mode != "dry-run":
        typer.echo("ERROR: apply mode is not built (issue-create API unverified)", err=True)
        raise typer.Exit(2)
    bodies: list[str] = []
    if existing is not None:
        try:
            bodies = [str(x.get("body", "")) for x in json.loads(existing.read_text("utf-8"))]
        except (OSError, json.JSONDecodeError, AttributeError) as e:
            typer.echo(f"ERROR: cannot read {existing}: {e}", err=True)
            raise typer.Exit(2) from e
    found = mine(_load_history(fixtures), cfg.friction, _now(now))
    audit = AuditLog(Path(cfg.audit.path), SystemClock())
    typer.echo("dry-run: nothing is written to GitHub")
    for p in plan_issues(found, existing_markers(bodies), cfg.friction, audit):
        typer.echo(f"{p.status}  {p.draft.marker}  {p.draft.title}")


@traffic_app.command("plan")
def traffic_plan(fixtures: HistoryOpt, config: ConfigOpt = Path("repopskit.yml")) -> None:
    """Print label, duplicate, bot-spam and batching proposals for open PRs. Writes nothing."""
    from repopskit.friction.traffic import plan_traffic

    cfg = _settings(config)
    plan = plan_traffic(_load_history(fixtures).prs, cfg.traffic)
    for la in plan.labels:
        typer.echo(f"label #{la.number}: {','.join(la.labels) or '-'}")
    for g in plan.duplicates:
        close = ",".join(map(str, g.close))
        typer.echo(f"duplicate ({g.author}, {g.title!r}): keep {g.keep}, close {close}")
    for sp in plan.spam:
        typer.echo(f"bot spam {sp.author}: {len(sp.numbers)} open PRs > limit {sp.limit}")
    for b in plan.batches:
        typer.echo(f"batch {b.author}: {','.join(map(str, b.numbers))} on {','.join(b.files)}")


@app.command("digest")
def digest(
    config: ConfigOpt = Path("repopskit.yml"),
    fixtures: Annotated[
        Path | None, typer.Option("--fixtures", help="History dir for friction findings.")
    ] = None,
    out: Annotated[Path, typer.Option(help="Digest path (inside the repo).")] = Path(
        "out/digest.md"
    ),
    repo_root: Annotated[Path, typer.Option(help="Digest must stay inside this directory.")] = Path(
        "."
    ),
    now: NowOpt = None,
) -> None:
    """Write the weekly Markdown digest from the DB (metrics, flaky) and optional friction data."""
    from repopskit.collect import collect
    from repopskit.digest import render_digest
    from repopskit.errors import FrictionError, MLError

    cfg = _settings(config)
    root = repo_root.resolve()
    target = (out if out.is_absolute() else root / out).resolve()
    if target == root or root not in target.parents:
        typer.echo(f"ERROR: {target} is not a file inside {root}", err=True)
        raise typer.Exit(2)
    moment = _now(now)
    try:
        c = collect(cfg, moment, fixtures)
    except (MLError, FrictionError) as e:
        typer.echo(f"ERROR: {e}", err=True)
        raise typer.Exit(2) from e
    text = render_digest(
        moment, c.metrics, c.flaky, c.findings, cfg.flaky.quarantine_threshold, c.notes
    )
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")
    except OSError as e:
        typer.echo(f"ERROR: cannot write {target}: {e}", err=True)
        raise typer.Exit(2) from e
    typer.echo(f"wrote {out}")
