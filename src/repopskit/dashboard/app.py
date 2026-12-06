"""Streamlit pages over `collect()`. Run: streamlit run src/repopskit/dashboard/app.py.

Reads REPOPSKIT_CONFIG (default repopskit.yml) and optional REPOPSKIT_FIXTURES (history dir).
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

import streamlit as st

from repopskit.clock import SystemClock
from repopskit.collect import collect
from repopskit.config import load_settings
from repopskit.errors import RepOpsKitError


def _rows(d: dict[str, object]) -> list[dict[str, object]]:
    return [{"metric": k, "value": "n/a" if v is None else v} for k, v in d.items()]


def main() -> None:
    st.set_page_config(page_title="RepOpsKit", layout="wide")
    st.title("RepOpsKit")
    page = st.sidebar.radio("Page", ["Metrics", "Flaky tests", "Friction"])
    fixtures = os.environ.get("REPOPSKIT_FIXTURES")
    try:
        cfg = load_settings(Path(os.environ.get("REPOPSKIT_CONFIG", "repopskit.yml")))
        now: datetime = SystemClock().now()
        data = collect(cfg, now, Path(fixtures) if fixtures else None)
    except RepOpsKitError as e:
        st.error(str(e))
        return
    for note in data.notes:
        st.info(note)
    if page == "Metrics":
        m = data.metrics
        st.caption(f"Window: last {m['window_days']} days")
        st.subheader("DORA")
        st.table(_rows(m["dora"]))
        st.subheader("Pull requests")
        st.table(_rows(m["pull_requests"]))
        st.subheader("CI")
        st.table(_rows({k: v for k, v in m["ci"].items() if k != "median_job_duration_s"}))
        st.bar_chart(m["ci"]["median_job_duration_s"])
    elif page == "Flaky tests":
        if data.flaky is None:
            st.write("No test results ingested.")
        else:
            st.dataframe(
                [
                    {
                        "test": f.test_id,
                        "P(flaky)": round(f.probability, 3),
                        "rule": f.rule_flag,
                        "failed attempts": f.failed_attempts,
                        "wasted min (upper bound)": f.wasted_minutes,
                    }
                    for f in data.flaky
                ]
            )
    else:
        if data.findings is None:
            st.write("Set REPOPSKIT_FIXTURES to a history directory to see friction findings.")
        for f in data.findings or []:
            st.text(
                f"[{f.severity}] {f.kind}: {' '.join(f.title.split())}"
            )  # untrusted: no markdown
            st.json({"evidence": f.evidence, "ids": list(f.ids), "fix": f.proposed_fix})


main()
