import io
import json
import shutil
import subprocess
import sys

import pytest

from teamkb.cli import run

GIT = shutil.which("git")


def kb(tmp_path, *argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    code = run(["--dir", str(tmp_path / "kb"), *argv], stdin=io.StringIO(stdin), out=out, err=err)
    return code, out.getvalue(), err.getvalue()


@pytest.fixture
def kbdir(tmp_path):
    assert kb(tmp_path, "init")[0] == 0
    return tmp_path


def test_init_twice(tmp_path):
    assert "created" in kb(tmp_path, "init")[1]
    assert "already exists" in kb(tmp_path, "init")[1]


def test_add_get_list_search(kbdir):
    code, out, _ = kb(
        kbdir, "--agent", "chief", "add", "Return policy", "-b", "30 days", "-t", "policy"
    )
    assert (code, out) == (0, "added return-policy\n")
    code, out, _ = kb(kbdir, "get", "return-policy")
    assert "# Return policy" in out
    assert "last agent: chief" in out
    assert "30 days" in out
    assert "return-policy" in kb(kbdir, "list")[1]
    assert "return-policy" in kb(kbdir, "search", "30", "days")[1]
    assert kb(kbdir, "search", "zebra")[1] == "no matches\n"
    data = json.loads(kb(kbdir, "get", "return-policy", "--json")[1])
    assert data["tags"] == ["policy"]
    data = json.loads(kb(kbdir, "search", "policy", "--json")[1])
    assert data[0]["id"] == "return-policy"
    assert json.loads(kb(kbdir, "list", "--json")[1])[0]["agent"] == "chief"


def test_env_defaults(kbdir, monkeypatch):
    monkeypatch.setenv("KB_AGENT", "desk")
    monkeypatch.setenv("KB_OWNER", "front-desk")
    kb(kbdir, "add", "Hours", "-b", "9-5")
    note = json.loads(kb(kbdir, "get", "hours", "--json")[1])
    assert (note["agent"], note["owner"]) == ("desk", "front-desk")


def test_kb_dir_env(tmp_path, monkeypatch):
    monkeypatch.setenv("KB_DIR", str(tmp_path / "envkb"))
    assert run(["init"], out=io.StringIO(), err=io.StringIO()) == 0
    assert (tmp_path / "envkb" / ".kb").exists()


def test_add_from_stdin_and_json(kbdir):
    assert kb(kbdir, "add", "Notes", "-f", "-", stdin="line one\n")[0] == 0
    assert "line one" in kb(kbdir, "get", "notes")[1]
    assert kb(kbdir, "add", "Min stock", "--json", "-b", '{"tubes": 10}')[0] == 0
    assert '"tubes": 10' in kb(kbdir, "get", "min-stock")[1]
    code, _, err = kb(kbdir, "add", "Bad", "--json", "-b", "{nope")
    assert code == 1
    assert "not valid JSON" in err


def test_add_from_file(kbdir, tmp_path):
    f = tmp_path / "in.md"
    f.write_text("from a file")
    kb(kbdir, "add", "Filed", "-f", str(f))
    assert "from a file" in kb(kbdir, "get", "filed")[1]


def test_edit_history_versions(kbdir):
    kb(kbdir, "--agent", "chief", "add", "Plan", "-b", "one")
    assert kb(kbdir, "--agent", "qa", "edit", "plan", "-a", "two")[1] == "updated plan\n"
    assert kb(kbdir, "edit", "plan", "-a", "")[1].startswith("no change")
    out = kb(kbdir, "history", "plan")[1]
    assert "v1" in out
    assert "add   by chief" in out
    assert "v2" in out
    assert "edit  by qa" in out
    assert "one\n" in kb(kbdir, "get", "plan", "--version", "1")[1]
    assert len(json.loads(kb(kbdir, "history", "plan", "--json")[1])) == 2


def test_edit_json_and_tags(kbdir):
    kb(kbdir, "add", "Cfg", "--json", "-b", '{"a": 1}')
    kb(kbdir, "edit", "cfg", "--json", '{"a": 2}', "--add-tag", "x", "--title", "Config")
    note = json.loads(kb(kbdir, "get", "cfg", "--json")[1])
    assert (note["data"], note["tags"], note["title"]) == ({"a": 2}, ["x"], "Config")
    out = kb(kbdir, "tags")[1]
    assert "1  x" in out


def test_edit_with_editor(kbdir, tmp_path, monkeypatch):
    script = tmp_path / "ed.py"
    script.write_text("import sys\nopen(sys.argv[1], 'a').write('added by editor\\n')\n")
    monkeypatch.setenv("EDITOR", f"{sys.executable} {script}")
    monkeypatch.delenv("VISUAL", raising=False)
    kb(kbdir, "add", "E", "-b", "start")
    assert kb(kbdir, "edit", "e")[0] == 0
    assert "added by editor" in kb(kbdir, "get", "e")[1]
    kb(kbdir, "add", "J", "--json", "-b", '{"k": 1}')
    script.write_text("import sys\nopen(sys.argv[1], 'w').write('{\"k\": 5}')\n")
    assert kb(kbdir, "edit", "j")[0] == 0
    assert '"k": 5' in kb(kbdir, "get", "j")[1]


def test_edit_without_editor_errors(kbdir, monkeypatch):
    monkeypatch.delenv("EDITOR", raising=False)
    monkeypatch.delenv("VISUAL", raising=False)
    kb(kbdir, "add", "E")
    code, _, err = kb(kbdir, "edit", "e")
    assert code == 1
    assert "nothing to change" in err


def test_secret_refused_and_pii_warning(kbdir):
    code, _, err = kb(kbdir, "add", "Key", "-b", "xai-" + "z" * 32)
    assert code == 1
    assert "secret" in err
    code, _, err = kb(kbdir, "add", "Lead", "-b", "call 555-123-4567")
    assert code == 0
    assert "personal data" in err


def test_errors_and_empty(kbdir, tmp_path):
    assert kb(kbdir, "list")[1] == "no notes\n"
    code, _, err = kb(kbdir, "get", "ghost")
    assert code == 1
    assert "no note" in err
    code, _, err = kb(tmp_path / "other", "list")
    assert code == 1
    assert "kb init" in err


def test_verify_cli(kbdir):
    kb(kbdir, "add", "A")
    assert kb(kbdir, "verify")[1].startswith("ok: 1 notes")
    (kbdir / "kb" / "notes" / "bad.md").write_text("junk")
    code, out, _ = kb(kbdir, "verify")
    assert code == 2
    assert "problem: bad.md" in out


def test_sync_requires_git_repo(kbdir):
    code, _, err = kb(kbdir, "sync")
    assert code == 1
    assert "not a git repository" in err


def _git(cwd, *args):
    subprocess.run(
        [GIT, "-C", str(cwd), *args],
        check=True,
        capture_output=True,
        env={
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.invalid",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.invalid",
            "HOME": str(cwd),
            "PATH": "/usr/bin:/bin",
        },
    )


@pytest.mark.skipif(GIT is None, reason="git not installed")
def test_sync_round_trip_survives_reset(tmp_path, monkeypatch):
    """Machine A writes and syncs; a fresh machine B clones and sees everything."""
    for k, v in {
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
    }.items():
        monkeypatch.setenv(k, v)
    remote = tmp_path / "remote.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    a = tmp_path / "a"
    _git(tmp_path, "clone", "-q", str(remote), str(a / "kb"))
    assert kb(a, "init")[0] == 0
    kb(a, "--agent", "chief", "add", "Vendor list", "-b", "tubes from the regional distributor")
    code, out, err = kb(a, "--agent", "chief", "sync")
    assert code == 0, err
    assert "committed" in out
    assert "pushed" in out
    assert "nothing new" in kb(a, "sync", "--no-push")[1]

    b = tmp_path / "b"
    _git(tmp_path, "clone", "-q", str(remote), str(b / "kb"))
    assert "regional distributor" in kb(b, "get", "vendor-list")[1]
    assert kb(b, "verify")[0] == 0


@pytest.mark.skipif(GIT is None, reason="git not installed")
def test_sync_without_remote(kbdir, monkeypatch):
    monkeypatch.setenv("GIT_AUTHOR_NAME", "t")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "t@example.invalid")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "t")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "t@example.invalid")
    _git(kbdir / "kb", "init", "-q", "-b", "main")
    kb(kbdir, "add", "Local only")
    code, out, _ = kb(kbdir, "sync", "-m", "manual")
    assert code == 0
    assert "committed locally only" in out


def test_module_entry_point(tmp_path):
    res = subprocess.run(
        [sys.executable, "-m", "teamkb", "--dir", str(tmp_path / "k"), "init"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0
    assert "created" in res.stdout
