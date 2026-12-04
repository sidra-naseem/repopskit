"""Plain-text formatting of ML results. Numbers are printed as measured, never rounded up."""

from __future__ import annotations

from repopskit.config import FlakySettings
from repopskit.ml.anomaly import Scored
from repopskit.ml.evaluate import PRF, AnomalyEval, FlakyEval
from repopskit.ml.flaky import FlakyReport


def format_flaky(report: FlakyReport, cfg: FlakySettings, *, synthetic: bool) -> list[str]:
    lines = []
    if synthetic:
        lines.append(
            "DATA: SYNTHETIC (generated history, ADR-022); numbers describe the generator."
        )
    lines.append(
        f"commits: train={report.train_commits} test={report.test_commits} "
        f"train_rule_positives={report.train_positives} threshold={cfg.quarantine_threshold} "
        f"attempt_minutes={cfg.attempt_minutes} (assumed)"
    )
    lines.append(
        "ranking uses a model trained on the first commits and scores all commits (in-sample); "
        "see the eval for held-out numbers"
    )
    lines.append("ranked by wasted minutes (reruns x attempt_minutes), flagged tests only:")
    shown = [f for f in report.findings if f.flagged(cfg.quarantine_threshold) or f.rule_flag]
    for f in shown:
        lines.append(
            f"  {f.test_id} p={f.probability:.3f} rule={'yes' if f.rule_flag else 'no'} "
            f"failed_attempts={f.failed_attempts} reruns={f.rerun_failures} "
            f"mixed_commits={f.mixed_commits} wasted_min={f.wasted_minutes:.1f}"
        )
    if not shown:
        lines.append("  (none)")
    return lines


def _prf(name: str, m: PRF, predicted: set[str]) -> str:
    return (
        f"  {name}: precision={m.precision:.3f} recall={m.recall:.3f} f1={m.f1:.3f} "
        f"tp={m.tp} fp={m.fp} fn={m.fn} predicted={len(predicted)}"
    )


def format_flaky_eval(ev: FlakyEval, *, synthetic: bool) -> list[str]:
    lines = ["eval vs planted P4 (held-out later commits)" + (" [SYNTHETIC]" if synthetic else "")]
    lines.append(
        f"  commits: train={ev.train_commits} test={ev.test_commits} "
        f"train_rule_positives={ev.train_positives}"
    )
    lines.append(_prf("rule      ", ev.rule, ev.rule_predicted))
    lines.append(_prf("classifier", ev.classifier, ev.classifier_predicted))
    lines.append("  observed per planted test (all commits):")
    for o in sorted(ev.observed.values(), key=lambda x: x.test_id):
        lines.append(
            f"    {o.test_id}: failed_attempts={o.failed_attempts}/{o.attempts} "
            f"commits={o.commits} mixed_commits={o.mixed_commits}"
        )
    return lines


def format_anomaly(scored: list[Scored], *, synthetic: bool) -> list[str]:
    lines = []
    if synthetic:
        lines.append("DATA: SYNTHETIC (generated history, ADR-022).")
    flagged = [s for s in scored if s.flagged]
    lines.append(f"scored runs: {len(scored)}  flagged: {len(flagged)}")
    for s in flagged:
        kind = "sustained" if s.sustained else "spike"
        lines.append(
            f"  {s.workflow}/{s.job} run={s.run_id} {s.seconds:.0f}s "
            f"(median {s.median:.0f}s, MAD {s.mad:.1f}s, z={s.z:.1f}) {kind}"
        )
    return lines


def format_anomaly_eval(ev: AnomalyEval, *, synthetic: bool) -> list[str]:
    return [
        "eval vs planted P10" + (" [SYNTHETIC]" if synthetic else ""),
        f"  planted slowdown runs flagged: {ev.planted_flagged}/{ev.planted_runs} "
        f"(sustained: {ev.planted_sustained}/{ev.planted_runs})",
        f"  transient spike: flagged={ev.spike_flagged} sustained={ev.spike_sustained}",
        f"  other flagged runs (false positives, spike excluded): {ev.other_flagged}",
        f"  sustained false positives (spike included): {ev.sustained_false_positives}",
        f"  runs scored: {ev.scored_runs}",
    ]
