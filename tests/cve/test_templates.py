"""Template-filter reachability (GHSA-cpwx-vrp4-4pq7: the `|attr` filter)."""

from pathlib import Path

from repopskit.cve.reachability import scan_tree

SYM = ["jinja2.filters.do_attr"]


def scan(root: Path, **kw: object):  # type: ignore[no-untyped-def]
    return scan_tree(
        root,
        SYM,
        template_filters=["attr"],
        context_symbols=["jinja2.sandbox"],
        **kw,  # type: ignore[arg-type]
    )


def test_template_using_attr_is_reachable_with_file_line(tmp_path: Path) -> None:
    (tmp_path / "templates").mkdir()
    (tmp_path / "templates" / "a.html").write_text("<p>x</p>\n{{ user|attr('name') }}\n")
    res = scan(tmp_path)
    assert res.status == "reachable"
    e = res.evidence[0]
    assert (e.file, e.line, e.kind) == ("templates/a.html", 2, "template-filter")


def test_attr_spacing_and_j2_extension(tmp_path: Path) -> None:
    (tmp_path / "m.j2").write_text("{% set x = u | attr('a') %}\n")
    assert scan(tmp_path).status == "reachable"


def test_templates_without_attr_are_unreachable(tmp_path: Path) -> None:
    (tmp_path / "a.html").write_text("{{ o.id }} {{ o.items|attribute }} {{ n|length }}\n")
    res = scan(tmp_path)
    assert res.status == "unreachable"
    assert res.templates_scanned == 1
    assert res.context_note == "jinja2.sandbox is not used (no import or reference found)"


def test_no_template_files_is_unknown(tmp_path: Path) -> None:
    (tmp_path / "m.py").write_text("import os\n")
    res = scan(tmp_path)
    assert res.status == "unknown"
    assert res.treated_as_reachable


def test_python_reference_to_filter_function_is_reachable(tmp_path: Path) -> None:
    (tmp_path / "m.py").write_text("from jinja2.filters import do_attr\ndo_attr(e, o, 'x')\n")
    res = scan(tmp_path)
    assert res.status == "reachable"
    assert res.evidence[0].file == "m.py"


def test_python_evidence_makes_reachable_even_without_templates(tmp_path: Path) -> None:
    (tmp_path / "m.py").write_text("from jinja2.filters import do_attr\n")
    assert scan(tmp_path).status == "reachable"


def test_sandbox_use_is_a_separate_line_not_the_status(tmp_path: Path) -> None:
    (tmp_path / "a.html").write_text("{{ o.id }}\n")
    (tmp_path / "m.py").write_text("from jinja2.sandbox import SandboxedEnvironment\n")
    res = scan(tmp_path)
    assert res.status == "unreachable"
    assert res.context_note == "jinja2.sandbox is used at m.py:1"


def test_configured_extensions_are_honoured(tmp_path: Path) -> None:
    (tmp_path / "a.tpl").write_text("{{ u|attr('x') }}\n")
    assert scan(tmp_path).status == "unknown"
    assert scan(tmp_path, template_extensions=(".tpl",)).status == "reachable"
