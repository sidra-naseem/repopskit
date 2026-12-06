# ruff: noqa: E501
"""Plain-text formatting of ML results. Numbers are printed as measured, never rounded up."""

from __future__ import annotations

from repopskit.config import FlakySettings
from repopskit.ml.anomaly import Scored
from repopskit.ml.evaluate import PRF, AnomalyEval, FlakyEval
from repopskit.ml.flaky import FlakyReport
from repopskit.ml.triage_eval import TriageEval, _div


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


def format_eval_markdown(
    flaky: FlakyEval,
    anomaly: AnomalyEval,
    triage_dev: TriageEval,
    triage_test: TriageEval,
    settings: dict[str, object],
) -> str:
    """The out/eval.md body. Every number is copied from a measurement; data is synthetic."""
    lines = ["# RepOpsKit ML evaluation", ""]
    lines += [
        "Flaky and anomaly data are SYNTHETIC (ADR-022): those numbers describe the generators. "
        "Triage data is a REAL/SYNTHETIC mix, labelled per log (ADR-025).",
        "",
    ]
    lines += ["Settings: " + ", ".join(f"{k}={v}" for k, v in settings.items()), ""]
    lines += ["## Flaky tests (planted P4), held-out later commits", ""]
    lines += ["| model | precision | recall | f1 | tp | fp | fn |", "|---|---|---|---|---|---|---|"]
    for name, m in (("rule", flaky.rule), ("classifier", flaky.classifier)):
        lines.append(
            f"| {name} | {m.precision:.3f} | {m.recall:.3f} | {m.f1:.3f} | {m.tp} | {m.fp} | {m.fn} |"
        )
    lines += [
        "",
        f"Commits: train={flaky.train_commits}, test={flaky.test_commits}; "
        f"train rule positives={flaky.train_positives}. The classifier is trained on the "
        "rule's labels, so it is not independent evidence.",
        "",
    ]
    lines += [
        "| planted test | failed attempts | attempts | commits | mixed commits |",
        "|---|---|---|---|---|",
    ]
    for o in sorted(flaky.observed.values(), key=lambda x: x.test_id):
        lines.append(
            f"| {o.test_id} | {o.failed_attempts} | {o.attempts} | {o.commits} | {o.mixed_commits} |"
        )
    lines += ["", "## Anomaly (planted P10)", ""]
    lines += [f"- {x[2:]}" for x in format_anomaly_eval(anomaly, synthetic=True)[1:]]
    lines += _triage_section(triage_dev, triage_test)
    return "\n".join(lines)


def _fmt(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.3f}"


def _triage_section(dev: TriageEval, test: TriageEval) -> list[str]:
    cats = [sc.category for sc in test.scores]
    lines = ["", "## Log triage", ""]
    lines += [
        "Labelled set: tests/fixtures/logs/labelled.json. REAL logs are pytest output captured from "
        "a planted OrderTrack copy; SYNTHETIC logs are hand-written (infra, dependency and the "
        "rest), not GitHub run logs. Rules were written from the DEV split only. The TEST split "
        "was scored once; no rule, threshold or seed was changed after seeing it.",
        "The LLM stage here is a FakeLLM stand-in that always answers unknown: it measures "
        "rule coverage, not a real model.",
        "",
    ]
    for name, ev, note in (
        ("TEST", test, "held out; this is the reported accuracy"),
        ("DEV", dev, "rules were fitted to this split; a fit check, not evidence"),
    ):
        src = ", ".join(f"{k}={v}" for k, v in sorted(ev.by_source.items()))
        cbs = ", ".join(f"{k} {c}/{n}" for k, (c, n) in sorted(ev.correct_by_source.items()))
        lines += [
            f"### {name} split ({note})",
            "",
            f"- logs: {ev.total} ({src}); accuracy {ev.accuracy:.3f}; correct by source: {cbs}",
            f"- resolved by rules: {ev.rule_resolved}/{ev.total} "
            f"({_fmt(_div(ev.rule_resolved, ev.total))}), of which correct {ev.rules_only_correct}",
            f"- sent to the LLM stage: {ev.routed_to_llm}/{ev.total}; "
            f"answered by the stand-in: {ev.llm_answered}",
            f"- unknown rate: {ev.unknown}/{ev.total} ({_fmt(_div(ev.unknown, ev.total))})",
            f"- wrong: {', '.join(ev.wrong_ids) or 'none'}",
            "",
            "| category | precision | recall | support |",
            "|---|---|---|---|",
        ]
        lines += [
            f"| {sc.category} | {_fmt(sc.precision)} | {_fmt(sc.recall)} | {sc.support} |"
            for sc in ev.scores
        ]
        lines += ["", "Confusion (rows = label, columns = predicted):", ""]
        lines += [
            "| label / predicted | " + " | ".join(cats) + " |",
            "|---" * (len(cats) + 1) + "|",
        ]
        lines += [
            f"| {a} | " + " | ".join(str(ev.confusion[a][b]) for b in cats) + " |" for a in cats
        ]
        lines.append("")
    return lines
