from repopskit.deps.parser import parse_requirements


def test_plain_pins_comments_and_blank_lines() -> None:
    r = parse_requirements("# top\n\nfastapi==0.165.0  # web\nSQLAlchemy == 2.0.50\n")
    assert [(p.name, p.version, p.line) for p in r.pins] == [
        ("fastapi", "0.165.0", 3),
        ("sqlalchemy", "2.0.50", 4),
    ]
    assert r.unsupported == []


def test_extras_and_markers() -> None:
    r = parse_requirements('uvicorn[standard, foo]==0.55.0 ; python_version >= "3.11"\n')
    (p,) = r.pins
    assert p.name == "uvicorn" and p.extras == ["foo", "standard"]
    assert p.marker == 'python_version >= "3.11"'


def test_name_normalised() -> None:
    (p,) = parse_requirements("Python_Multipart==0.0.30").pins
    assert p.name == "python-multipart"


def test_unsupported_lines_are_reported_not_raised() -> None:
    text = (
        "-r other.txt\n-e .\nrequests>=2\nfoo~=1.0\nbar==1.*\n"
        "git+https://x/y.git#egg=y\n--index-url https://x\nbaz\n!!!\nok==1.0.0\n"
    )
    r = parse_requirements(text)
    assert [p.name for p in r.pins] == ["ok"]
    assert [u.line for u in r.unsupported] == [1, 2, 3, 4, 5, 6, 7, 8, 9]
    assert all(u.reason for u in r.unsupported)


def test_hash_options_and_continuations() -> None:
    r = parse_requirements("a==1.0 \\\n    --hash=sha256:abc\nb==2.0\n")
    assert [p.name for p in r.pins] == ["a", "b"]
    assert r.unsupported == []


def test_non_pep440_version_unsupported() -> None:
    r = parse_requirements("a==not.a.version\n")
    assert r.pins == [] and len(r.unsupported) == 1


def test_empty_input() -> None:
    r = parse_requirements("")
    assert r.pins == [] and r.unsupported == []
