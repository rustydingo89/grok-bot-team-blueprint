import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "privacy_check", Path(__file__).resolve().parents[1] / "tools" / "privacy_check.py"
)
pc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pc)


def test_scan_finds_terms_secrets_contacts(tmp_path):
    f = tmp_path / "doc.md"
    f.write_text(
        "Welcome to Acme Widgets\n"
        "key = xai-" + "q" * 30 + "\n"
        "mail owner@realshop.test or call 099-201-3344\n"
        "safe: pat@example.com, 555-201-3344\n"
        "acmewidgetsplus is a different word\n"
    )
    terms = tmp_path / "terms"
    terms.write_text("# private\nAcme Widgets\n")
    findings = pc.scan([f, terms], pc.load_terms(terms), {terms})
    text = "\n".join(findings)
    assert "private term 'Acme Widgets'" in text
    assert "possible secret" in text
    assert "owner@realshop.test" in text
    assert "099-201-3344" in text
    assert "example.com" not in text
    assert "555-201-3344" not in text
    assert len(findings) == 4


def test_main_clean_folder(tmp_path, capsys):
    (tmp_path / "a.txt").write_text("nothing private here\n")
    assert pc.main(["--path", str(tmp_path), "--terms", str(tmp_path / "none")]) == 0
    assert "0 finding(s)" in capsys.readouterr().out


def test_load_terms_missing(tmp_path):
    assert pc.load_terms(tmp_path / "missing") == []


def test_allowlist_and_ignore_marker(tmp_path):
    f = tmp_path / "demo.sh"
    f.write_text(
        'kb add x -b "password: hunter2hunter2"\nreal 099-201-9999 # privacy-check: ignore\n'
    )
    assert pc.scan([f], [], set(), ["hunter2hunter2"]) == []
    assert pc.scan([f], [], set()) != []
