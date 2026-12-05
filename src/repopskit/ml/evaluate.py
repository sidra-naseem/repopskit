"""Evaluation against planted ground truth: precision/recall/F1, observed counts, anomaly hits."""

from __future__ import annotations

from dataclasses import dataclass

from repopskit.config import FlakySettings
from repopskit.ml.anomaly import Scored
from repopskit.ml.features import ResultRecord, compute_features, rule_flaky
from repopskit.ml.flaky import fit, predict, split_by_commit


@dataclass(frozen=True)
class PRF:
    tp: int
    fp: int
    fn: int
    precision: float
    recall: float
    f1: float


def prf(predicted: set[str], truth: set[str]) -> PRF:
    tp = len(predicted & truth)
    fp = len(predicted - truth)
    fn = len(truth - predicted)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return PRF(tp, fp, fn, precision, recall, f1)


@dataclass(frozen=True)
class Observed:
    test_id: str
    commits: int
    attempts: int
    failed_attempts: int
    mixed_commits: int


@dataclass(frozen=True)
class FlakyEval:
    train_commits: int
    test_commits: int
    train_positives: int
    rule: PRF
    classifier: PRF
    rule_predicted: set[str]
    classifier_predicted: set[str]
    observed: dict[str, Observed]  # over all commits, for each planted flaky test


def evaluate_flaky(records: list[ResultRecord], truth: set[str], cfg: FlakySettings) -> FlakyEval:
    """Rule and classifier are both scored on the held-out later commits only."""
    train, test = split_by_commit(records, cfg.train_fraction)
    model, positives = fit(train, cfg)
    test_feats = {t: f for t, f in compute_features(test).items() if f.commits >= cfg.min_runs}
    probs = predict(model, test_feats)
    rule_pred = {t for t, flag in rule_flaky(test, cfg.min_runs).items() if flag}
    clf_pred = {t for t, p in probs.items() if p >= cfg.quarantine_threshold}
    all_feats = compute_features(records)
    observed = {
        t: Observed(t, f.commits, f.attempts, f.failed_attempts, f.mixed_commits)
        for t, f in all_feats.items()
        if t in truth
    }
    return FlakyEval(
        len({r.run_id for r in train}),
        len({r.run_id for r in test}),
        positives,
        prf(rule_pred, truth),
        prf(clf_pred, truth),
        rule_pred,
        clf_pred,
        observed,
    )


@dataclass(frozen=True)
class AnomalyEval:
    planted_runs: int
    planted_flagged: int
    planted_sustained: int
    spike_flagged: bool
    spike_sustained: bool
    other_flagged: int  # flagged runs that are neither planted nor the spike
    sustained_false_positives: int  # sustained runs that are not planted (spike included)
    scored_runs: int


def evaluate_anomaly(
    scored: list[Scored], workflow: str, job: str, slow_ids: set[int], spike_id: int
) -> AnomalyEval:
    mine = [s for s in scored if s.workflow == workflow]
    target = {s.run_id: s for s in mine if s.job == job}
    planted = [target[r] for r in sorted(slow_ids) if r in target]
    spike = target.get(spike_id)
    return AnomalyEval(
        planted_runs=len(slow_ids),
        planted_flagged=sum(s.flagged for s in planted),
        planted_sustained=sum(s.sustained for s in planted),
        spike_flagged=bool(spike and spike.flagged),
        spike_sustained=bool(spike and spike.sustained),
        other_flagged=sum(
            s.flagged for s in mine if not (s.job == job and s.run_id in slow_ids | {spike_id})
        ),
        sustained_false_positives=sum(
            s.sustained for s in mine if not (s.job == job and s.run_id in slow_ids)
        ),
        scored_runs=len(mine),
    )
