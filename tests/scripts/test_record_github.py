import json
import sys
from pathlib import Path

import httpx
import pytest
import respx

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import record_github as rg  # noqa: E402

TOKEN = "ghp_SECRET_TOKEN_VALUE"
REPO = "o/r"
LINK = '<https://api.github.com/x?page=2>; rel="next"'
RATE = {"x-ratelimit-remaining": "59", "x-ratelimit-reset": "1700000000", "link": LINK}


def mock_all(router: respx.MockRouter) -> None:
    def ok(path: str, body: object) -> None:
        router.get(rg.API + path).mock(
            return_value=httpx.Response(200, json=body, headers={**RATE, "set-cookie": "s=1"})
        )

    ok(f"/repos/{REPO}/actions/runs", {"workflow_runs": [{"id": 11}, {"id": 10}]})
    ok(f"/repos/{REPO}/actions/runs/11/jobs", {"jobs": [{"id": 1}]})
    ok(f"/repos/{REPO}/pulls", [{"number": 7}, {"number": 6}])
    ok(f"/repos/{REPO}/pulls/7", {"number": 7, "merged": True})
    ok(f"/repos/{REPO}/pulls/7/reviews", [{"id": 5, "state": "APPROVED"}])


def test_records_files_meta_and_headers(tmp_path: Path) -> None:
    with respx.mock(assert_all_called=True) as router:
        mock_all(router)
        saved = rg.record(TOKEN, REPO, out=tmp_path)
        for call in router.calls:
            h = call.request.headers
            assert h["accept"] == "application/vnd.github+json"
            assert h["x-github-api-version"] == "2022-11-28"
            assert h["authorization"] == f"Bearer {TOKEN}"
        urls = [str(c.request.url) for c in router.calls]
    assert "per_page=5" in urls[0] and "state=all&per_page=5" in urls[2]
    assert saved == [
        "workflow_runs.json",
        "jobs.json",
        "pulls.json",
        "pull_detail.json",
        "reviews.json",
    ]
    assert json.loads((tmp_path / "pull_detail.json").read_text()) == {"number": 7, "merged": True}
    meta = json.loads((tmp_path / "_meta.json").read_text())
    assert set(meta) == {"workflow_runs", "jobs", "pulls", "pull_detail", "reviews"}
    assert meta["pulls"]["headers"] == RATE  # Link + x-ratelimit-* only, no set-cookie


def test_reviews_override(tmp_path: Path) -> None:
    with respx.mock(assert_all_called=False) as router:
        mock_all(router)
        router.get(rg.API + "/repos/x/y/pulls/3/reviews").mock(
            return_value=httpx.Response(200, json=[])
        )
        rg.record(TOKEN, REPO, "x/y", 3, out=tmp_path)
    assert json.loads((tmp_path / "reviews.json").read_text()) == []


def test_meta_written_on_failure(tmp_path: Path) -> None:
    with respx.mock() as router:
        router.get(rg.API + f"/repos/{REPO}/actions/runs").mock(
            return_value=httpx.Response(404, json={"message": "Not Found"}, headers=RATE)
        )
        with pytest.raises(httpx.HTTPStatusError):
            rg.record(TOKEN, REPO, out=tmp_path)
    meta = json.loads((tmp_path / "_meta.json").read_text())
    assert meta["workflow_runs"]["status"] == 404


def test_token_never_saved_or_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", TOKEN)
    monkeypatch.setattr(rg, "OUT", tmp_path)
    monkeypatch.setattr(rg, "ROOT", tmp_path.parent)
    with respx.mock() as router:
        mock_all(router)
        assert rg.main(["--record", "--pulls-repo", REPO]) == 0
    printed = capsys.readouterr()
    assert TOKEN not in printed.out + printed.err
    assert "saved 5 files" in printed.out
    for f in tmp_path.iterdir():
        assert TOKEN not in f.read_text() and "uthorization" not in f.read_text()


def test_missing_token_exits_with_error(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    assert rg.main(["--record"]) == 2
    assert "GITHUB_TOKEN" in capsys.readouterr().err
