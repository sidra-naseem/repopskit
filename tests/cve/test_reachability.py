"""Reachability scanner: reachable / unreachable / unknown, with file+line evidence."""

from pathlib import Path

import pytest

from repopskit.cve.reachability import scan_source, scan_tree

PM = ["python_multipart.parse_form"]
SANDBOX = ["jinja2.sandbox"]


@pytest.mark.parametrize(
    "code,line,kind",
    [
        ("from python_multipart import parse_form\nparse_form(h, s, f)\n", 2, "call"),
        ("import python_multipart\npython_multipart.parse_form(h, s, f)\n", 2, "call"),
        ("import python_multipart as pm\npm.parse_form(h, s, f)\n", 2, "call"),
        ("from python_multipart import parse_form as pf\npf(h, s, f)\n", 2, "call"),
        ("from python_multipart import parse_form\n", 1, "import"),
        ("import python_multipart as pm\nx = pm.parse_form\n", 2, "use"),
    ],
)
def test_symbol_use_is_evidence(code: str, line: int, kind: str) -> None:
    ev = scan_source("app/forms.py", code, PM)
    assert ev, code
    assert any(e.line == line and e.kind == kind and e.file == "app/forms.py" for e in ev)


@pytest.mark.parametrize(
    "code",
    [
        "import python_multipart\n",  # module imported, symbol never touched
        "from python_multipart import MultipartParser\nMultipartParser()\n",
        "def parse_form(): ...\nparse_form()\n",  # a local function with the same name
        "import os\nos.path.join('a')\n",
    ],
)
def test_no_evidence_when_symbol_not_used(code: str) -> None:
    assert scan_source("a.py", code, PM) == []


@pytest.mark.parametrize(
    "code",
    [
        "import jinja2.sandbox\n",
        "from jinja2 import sandbox\n",
        "from jinja2.sandbox import SandboxedEnvironment\n",
        "import jinja2\nenv = jinja2.sandbox.SandboxedEnvironment()\n",
        "from jinja2.sandbox import *\n",
    ],
)
def test_module_symbol_any_use_of_module_counts(code: str) -> None:
    assert scan_source("a.py", code, SANDBOX)


def test_plain_jinja2_use_is_not_sandbox_use() -> None:
    code = "from jinja2 import Environment\nEnvironment()\nimport jinja2\njinja2.Template('x')\n"
    assert scan_source("a.py", code, SANDBOX) == []


def test_tree_reachable_has_evidence_and_skips_venv(tmp_path: Path) -> None:
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "forms.py").write_text(
        "from python_multipart import parse_form\nparse_form(1)\n"
    )
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "x.py").write_text("import jinja2.sandbox\n")
    res = scan_tree(tmp_path, PM)
    assert res.status == "reachable"
    assert res.evidence[0].file == "app/forms.py"
    assert res.evidence[0].line == 2  # call line is listed before the import line
    assert scan_tree(tmp_path, SANDBOX).status == "unreachable"


def test_tree_unreachable_when_symbols_known_and_unused(tmp_path: Path) -> None:
    (tmp_path / "m.py").write_text("import os\n")
    res = scan_tree(tmp_path, SANDBOX)
    assert res.status == "unreachable"
    assert res.evidence == []


def test_tree_unknown_without_symbols() -> None:
    res = scan_tree(Path("."), None)
    assert res.status == "unknown"
    assert res.treated_as_reachable is True
    assert res.needs_human is True


def test_tree_unknown_when_a_file_cannot_be_parsed(tmp_path: Path) -> None:
    (tmp_path / "bad.py").write_text("def (:\n")
    res = scan_tree(tmp_path, SANDBOX)
    assert res.status == "unknown"
    assert res.unparsed == ["bad.py"]


def test_unparsable_file_does_not_hide_found_evidence(tmp_path: Path) -> None:
    (tmp_path / "bad.py").write_text("def (:\n")
    (tmp_path / "ok.py").write_text("import jinja2.sandbox\n")
    assert scan_tree(tmp_path, SANDBOX).status == "reachable"


def test_limits_text_never_says_safe(tmp_path: Path) -> None:
    res = scan_tree(tmp_path, SANDBOX)
    assert "dynamic imports" in res.limits and "transitive" in res.limits
    assert "safe" not in res.limits.lower()


@pytest.mark.parametrize(
    "code",
    [
        "from python_multipart.multipart import parse_form\nparse_form(1)\n",
        "from python_multipart import multipart\nmultipart.parse_form(1)\n",
    ],
)
def test_submodule_path_of_same_package_counts(code: str) -> None:
    assert scan_source("a.py", code, PM)
