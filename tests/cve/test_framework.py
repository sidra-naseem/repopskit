"""Framework-implied reachability: python-multipart used through FastAPI/Starlette."""

from pathlib import Path

import pytest

from repopskit.cve.framework import apply_framework, load_framework_implied
from repopskit.cve.reachability import scan_tree
from repopskit.errors import ConfigError

ROOT = Path(__file__).resolve().parents[2]
RULES = load_framework_implied(ROOT / "data" / "framework_implied.yml")
PM = ["python_multipart.parse_form"]
DIRECT = "from python_multipart import parse_form\nparse_form(1)\n"


def check(root: Path, pkg: str = "python-multipart", symbols: list[str] | None = PM):  # type: ignore[no-untyped-def]
    return apply_framework(scan_tree(root, symbols), root, pkg, RULES)


def write(root: Path, name: str, text: str) -> None:
    (root / name).write_text(text)


def test_shipped_file_has_only_python_multipart() -> None:
    assert set(RULES) == {"python-multipart"}


@pytest.mark.parametrize(
    "code,line",
    [
        ("from fastapi import FastAPI, Form\n\n\ndef h(a: str = Form()): ...\n", 4),
        ("from fastapi import UploadFile\n\n\nasync def h(f: UploadFile): ...\n", 4),
        ("import fastapi\n\n\ndef h(f=fastapi.File()): ...\n", 4),
        ("from starlette.requests import Request\n\n\nasync def h(request):\n"
         "    return await request.form()\n", 5),
    ],
)  # fmt: skip
def test_framework_use_without_direct_import_is_reachable_via_framework(
    tmp_path: Path, code: str, line: int
) -> None:
    write(tmp_path, "app.py", code)
    res = check(tmp_path)
    assert res.status == "reachable"
    assert res.indirect
    assert (res.evidence[0].file, res.evidence[0].line, res.evidence[0].kind) == (
        "app.py", line, "framework",
    )  # fmt: skip
    assert res.label == "reachable (via framework, indirect; inferred, not proven)"
    assert res.treated_as_reachable


def test_symbols_missing_still_triggers_for_listed_package(tmp_path: Path) -> None:
    write(tmp_path, "app.py", "from fastapi import Form\nx = Form()\n")
    assert check(tmp_path, symbols=None).status == "reachable"


@pytest.mark.parametrize(
    "code",
    [
        "from fastapi import FastAPI\napp = FastAPI()\n",  # framework, no form/file use
        "class Form: ...\nForm()\n",  # a local Form with no framework import
        "def h(request):\n    return request.form()\n",  # request.form() without a framework
        "from fastapi import Form\n",  # imported but never used
        "import os\n",
    ],
)
def test_no_trigger_leaves_result_unchanged(tmp_path: Path, code: str) -> None:
    write(tmp_path, "app.py", code)
    base = scan_tree(tmp_path, PM)
    res = check(tmp_path)
    assert res == base
    assert res.status == "unreachable"
    assert not res.indirect


def test_direct_call_stays_primary_evidence(tmp_path: Path) -> None:
    write(tmp_path, "forms.py", DIRECT)
    write(tmp_path, "ui.py", "from fastapi import Form\n\n\ndef h(a=Form()): ...\n")
    res = check(tmp_path)
    assert res.status == "reachable"
    assert not res.indirect
    assert (res.evidence[0].file, res.evidence[0].kind) == ("forms.py", "call")
    assert [e.kind for e in res.evidence].count("framework") == 1
    assert res.label == "reachable (2 use(s) found)"


def test_rule_applies_only_to_the_listed_package(tmp_path: Path) -> None:
    write(tmp_path, "app.py", "from fastapi import Form\nx = Form()\n")
    assert check(tmp_path, pkg="jinja2", symbols=["jinja2.sandbox"]).status == "unreachable"


def test_p3_attr_filter_is_not_affected(tmp_path: Path) -> None:
    write(tmp_path, "app.py", "from fastapi import Form\nx = Form()\n")
    write(tmp_path, "a.html", "{{ o.id }}\n")
    base = scan_tree(
        tmp_path, ["jinja2.filters.do_attr"], template_filters=["attr"],
    )  # fmt: skip
    res = apply_framework(base, tmp_path, "jinja2", RULES)
    assert res == base
    assert res.status == "unreachable"


def test_unparsable_file_does_not_crash(tmp_path: Path) -> None:
    write(tmp_path, "bad.py", "def (:\n")
    assert check(tmp_path).status == "unknown"


def test_bad_rules_file_raises_config_error(tmp_path: Path) -> None:
    p = tmp_path / "f.yml"
    p.write_text("python-multipart:\n  frameworks: [fastapi]\n")  # missing names
    with pytest.raises(ConfigError):
        load_framework_implied(p)
    assert load_framework_implied(tmp_path / "missing.yml") == {}
