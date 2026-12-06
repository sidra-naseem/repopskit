"""Flaky classifier: rule labels supervise a seeded LogisticRegression; ranked by wasted minutes."""

from __future__ import annotations

from dataclasses import dataclass

from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler

from repopskit.config import FlakySettings
from repopskit.errors import MLError
from repopskit.ml.features import ResultRecord, TestFeatures, compute_features, rule_flaky


@dataclass(frozen=True)
class FlakyFinding:
    test_id: str
    probability: float  # classifier P(flaky)
    rule_flag: bool  # same commit passed and failed
    failed_attempts: int
    rerun_failures: int
    mixed_commits: int
    wasted_minutes: (
        float  # rerun_failures x attempt_minutes; an upper bound, shared by co-failing tests
    )

    def flagged(self, threshold: float) -> bool:
        return self.probability >= threshold


@dataclass(frozen=True)
class FlakyReport:
    findings: list[FlakyFinding]  # ranked: wasted minutes desc, then probability desc
    train_commits: int
    test_commits: int
    train_positives: int


def split_by_commit(
    records: list[ResultRecord], train_fraction: float
) -> tuple[list[ResultRecord], list[ResultRecord]]:
    """Chronological split on whole commits (run ids), so no commit straddles train and test."""
    runs = sorted({r.run_id for r in records})
    cut = round(len(runs) * train_fraction)
    if cut < 1 or cut >= len(runs):
        raise MLError(f"cannot split {len(runs)} commits with train_fraction={train_fraction}")
    train_ids = set(runs[:cut])
    return (
        [r for r in records if r.run_id in train_ids],
        [r for r in records if r.run_id not in train_ids],
    )


def fit(train: list[ResultRecord], cfg: FlakySettings) -> tuple[Pipeline, int]:
    """Train on rule labels from the training commits. Returns (model, positive count)."""
    labels = rule_flaky(train, cfg.min_runs)
    feats = compute_features(train)
    ids = sorted(labels)
    y = [int(labels[t]) for t in ids]
    if len(set(y)) < 2:
        raise MLError("training commits need both rule-flaky and rule-stable tests")
    model = make_pipeline(
        StandardScaler(),
        LogisticRegression(class_weight="balanced", random_state=cfg.seed, max_iter=1000),
    )
    model.fit([feats[t].vector() for t in ids], y)
    return model, sum(y)


def predict(model: Pipeline, feats: dict[str, TestFeatures]) -> dict[str, float]:
    ids = sorted(feats)
    if not ids:
        return {}
    probs = model.predict_proba([feats[t].vector() for t in ids])[:, 1]
    return {t: float(p) for t, p in zip(ids, probs, strict=True)}


def analyze(records: list[ResultRecord], cfg: FlakySettings) -> FlakyReport:
    train, test = split_by_commit(records, cfg.train_fraction)
    model, positives = fit(train, cfg)
    feats = {t: f for t, f in compute_features(records).items() if f.commits >= cfg.min_runs}
    probs = predict(model, feats)
    findings = [
        FlakyFinding(
            test_id=t,
            probability=probs[t],
            rule_flag=f.mixed_commits > 0,
            failed_attempts=f.failed_attempts,
            rerun_failures=f.rerun_failures,
            mixed_commits=f.mixed_commits,
            wasted_minutes=f.rerun_failures * cfg.attempt_minutes,
        )
        for t, f in feats.items()
    ]
    findings.sort(key=lambda x: (-x.wasted_minutes, -x.probability, x.test_id))
    return FlakyReport(
        findings,
        len({r.run_id for r in train}),
        len({r.run_id for r in test}),
        positives,
    )
