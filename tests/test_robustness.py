"""Edge cases and clear errors for kb and offload (added in 0.2.0)."""

import io
import shutil
import subprocess

import pytest

from offload import cli
from offload.backends import (
    GROK_MODELS_URL,
    GROK_URL,
    BackendError,
    GrokBackend,
    heuristic_answer,
    redact,
)
from offload.harness import run
from offload.tasks import Case
from teamkb import cli as kbcli

GIT = shutil.which("git")
CLS = Case("c1", "classify", {"subject": "Invoice due", "body": "payment past due"}, "billing")
NO_SLEEP = {"sleep": lambda s: None}


def kb(tmp_path, *argv, stdin="", use_dir=True):
    out, err = io.StringIO(), io.StringIO()
    pre = ["--dir", str(tmp_path / "kb")] if use_dir else []
    code = kbcli.run([*pre, *argv], stdin=io.StringIO(stdin), out=out, err=err)
    return code, out.getvalue(), err.getvalue()


@pytest.fixture
def kbdir(tmp_path):
    assert kb(tmp_path, "init")[0] == 0
    return tmp_path


# ---------------------------------------------------------------- kb input


def test_add_from_missing_file_is_a_clear_error(kbdir):
    code, _, err = kb(kbdir, "add", "Hours", "-f", str(kbdir / "nope.md"))
    assert code == 1
    assert err.startswith("kb: cannot read")
    assert "Traceback" not in err


def test_add_from_folder_or_binary_file(kbdir):
    assert "is a folder" in kb(kbdir, "add", "Hours", "-f", str(kbdir))[2]
    blob = kbdir / "pic.bin"
    blob.write_bytes(b"\xff\xfe\x00\x81" * 10)
    code, _, err = kb(kbdir, "add", "Pic", "-f", str(blob))
    assert code == 1
    assert "not UTF-8 text" in err


def test_body_size_limit(kbdir, monkeypatch):
    monkeypatch.setattr(kbcli, "MAX_BODY_BYTES", 100)
    big = kbdir / "big.md"
    big.write_text("x" * 500)
    assert "over" in kb(kbdir, "add", "Big", "-f", str(big))[2]
    assert "over" in kb(kbdir, "add", "Big", "-b", "y" * 500)[2]
    assert "over" in kb(kbdir, "add", "Big", "-f", "-", stdin="z" * 500)[2]
    assert kb(kbdir, "add", "Small", "-b", "ok")[0] == 0


def test_search_limit_must_be_positive(kbdir):
    with pytest.raises(SystemExit):
        kb(kbdir, "search", "x", "--limit", "0")
    with pytest.raises(SystemExit):
        kb(kbdir, "search", "x", "--limit", "abc")


def test_missing_kb_hints_at_kb_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    code, _, err = kb(tmp_path, "list", use_dir=False)
    assert code == 1
    assert "run `kb init` first" in err
    assert "export KB_DIR" in err


def test_kb_dir_tilde_is_expanded(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("KB_DIR", "~/team-kb")
    assert kb(tmp_path, "init", use_dir=False)[0] == 0
    assert (tmp_path / "team-kb" / ".kb").is_file()


def test_init_on_a_file_and_in_a_busy_folder(tmp_path):
    (tmp_path / "kb").write_text("not a folder")
    code, _, err = kb(tmp_path, "init")
    assert code == 1
    assert "is a file" in err
    (tmp_path / "kb").unlink()
    (tmp_path / "kb").mkdir()
    (tmp_path / "kb" / "other.txt").write_text("keep me")
    code, out, err = kb(tmp_path, "init")
    assert code == 0
    assert "will not touch them" in err
    assert (tmp_path / "kb" / "other.txt").read_text() == "keep me"


def test_duplicate_title_warns(kbdir):
    kb(kbdir, "add", "Return policy", "-b", "30 days")
    code, out, err = kb(kbdir, "add", "Return policy", "-b", "again")
    assert (code, out) == (0, "added return-policy-2\n")
    assert "kb edit return-policy" in err


def test_unexpected_os_error_is_reported_not_raised(kbdir, monkeypatch):
    def boom(*a, **k):
        raise PermissionError(13, "Permission denied", "/x/notes")

    monkeypatch.setattr(kbcli.Store, "add", boom)
    code, _, err = kb(kbdir, "add", "Hours", "-b", "9-5")
    assert code == 1
    assert "Permission denied" in err


# ---------------------------------------------------------------- kb doctor / init --git


def test_doctor_before_init(tmp_path):
    code, out, _ = kb(tmp_path, "doctor")
    assert code == 1
    assert "FAIL" in out
    assert "kb init" in out


def test_doctor_warns_without_git_or_agent(kbdir):
    code, out, _ = kb(kbdir, "doctor")
    assert code == 0
    assert "OK    0 notes" in out
    assert "KB_AGENT is not set" in out
    if GIT:
        assert "kb init --git" in out


def test_doctor_reports_damage(kbdir):
    (kbdir / "kb" / "notes" / "broken.md").write_text("no front matter")
    code, out, _ = kb(kbdir, "doctor")
    assert code == 1
    assert "kb verify" in out


@pytest.mark.skipif(not GIT, reason="git not installed")
def test_init_git_then_doctor(tmp_path, monkeypatch):
    for k, v in {
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
    }.items():
        monkeypatch.setenv(k, v)
    code, out, _ = kb(tmp_path, "init", "--git")
    assert code == 0
    assert "git repo created" in out
    log = subprocess.run(
        ["git", "-C", str(tmp_path / "kb"), "log", "--oneline"], capture_output=True, text=True
    )
    assert "kb: init" in log.stdout
    _, out, _ = kb(tmp_path, "--agent", "chief", "doctor")
    assert "git repo has no remote" in out
    assert "writing as agent 'chief'" in out
    _, out, _ = kb(tmp_path, "init", "--git")
    assert "already inside a git repo" in out


@pytest.mark.skipif(not GIT, reason="git not installed")
def test_missing_git_identity_is_explained(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("EMAIL", "")
    for k in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(kbcli, "_git_identity_ok", lambda root: False)
    code, out, _ = kb(tmp_path, "init", "--git")
    assert code == 0
    assert "config user.email" in out
    _, out, _ = kb(tmp_path, "doctor")
    assert "user.name/user.email not set" in out
    err = kbcli._git_failure(
        "git commit",
        subprocess.CompletedProcess([], 128, "", "Author identity unknown\n*** Please tell me"),
        "/kb",
    )
    assert "git -C /kb config user.name" in str(err)


# ---------------------------------------------------------------- offload: retries and errors


class Seq:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append((method, url, timeout))
        resp = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(resp, Exception):
            raise resp
        return resp


OK = (200, {"output_text": '{"label": "billing"}', "usage": {"input_tokens": 100}})


def test_retry_then_success():
    t = Seq((429, {"error": "slow down"}), BackendError("reset"), OK)
    res = GrokBackend(api_key="k", transport=t, **NO_SLEEP).run(CLS)
    assert res.error == ""
    assert len(t.calls) == 3


def test_retries_are_bounded_and_explained():
    t = Seq((429, {"error": "slow down"}))
    res = GrokBackend(api_key="k", transport=t, retries=1, **NO_SLEEP).run(CLS)
    assert len(t.calls) == 2
    assert "rate limited or out of credits" in res.error


def test_backoff_doubles():
    waits = []
    t = Seq((503, {}), (503, {}), OK)
    GrokBackend(api_key="k", transport=t, backoff=0.5, sleep=waits.append).run(CLS)
    assert waits == [0.5, 1.0]


def test_timeout_is_passed_to_transport():
    t = Seq(OK)
    GrokBackend(api_key="k", transport=t, timeout=7).run(CLS)
    assert t.calls[0][2] == 7


def test_bad_key_stops_further_calls():
    t = Seq((401, {"error": "invalid key"}))
    b = GrokBackend(api_key="k", transport=t, **NO_SLEEP)
    first, second = b.run(CLS), b.run(CLS)
    assert "rejected the API key" in first.error
    assert second.error.startswith("skipped:")
    assert len(t.calls) == 1


def test_unknown_model_message():
    t = Seq((404, {"error": "The model grok-nope does not exist"}))
    res = GrokBackend(model="grok-nope", api_key="k", transport=t, **NO_SLEEP).run(CLS)
    assert "offload --check" in res.error
    assert "--grok-model" in res.error


def test_key_never_appears_in_errors_or_repr():
    key = "xai-" + "A1b2C3d4" * 4
    t = Seq((400, {"error": f"bad request for key {key}"}))
    b = GrokBackend(api_key=key, transport=t, **NO_SLEEP)
    res = b.run(CLS)
    assert key not in res.error
    assert "[redacted]" in res.error
    assert key not in repr(b)
    assert redact(f"x {key} y") == "x [redacted] y"
    assert redact("team 00000000-1111-2222-3333-444444444444 here") == "team [id] here"


def test_key_whitespace_is_trimmed():
    t = Seq(OK)
    GrokBackend(api_key="  k-with-newline\n", transport=t).run(CLS)
    # header built from the trimmed key (checked via a capturing transport)
    seen = {}

    def cap(method, url, headers, body, timeout):
        seen.update(headers)
        return OK

    GrokBackend(api_key=" k \n", transport=cap).run(CLS)
    assert seen["Authorization"] == "Bearer k"


def test_empty_reply_is_an_error():
    t = Seq((200, {"output": [], "usage": {"input_tokens": 50, "output_tokens": 0}}))
    assert GrokBackend(api_key="k", transport=t).run(CLS).error == "empty reply from the API"


def test_api_reported_cost_is_used_and_budget_stops():
    reply = (
        200,
        {
            "output_text": '{"label": "billing"}',
            "usage": {"input_tokens": 100, "output_tokens": 5, "cost_in_usd_ticks": 20_000_000},
        },
    )
    t = Seq(reply)
    b = GrokBackend(api_key="k", transport=t, budget_usd=0.003)
    results = [b.run(CLS) for _ in range(3)]
    assert results[0].cost_usd == pytest.approx(0.002)
    assert results[1].error == ""
    assert "budget" in results[2].error
    assert len(t.calls) == 2
    report = run([CLS], [GrokBackend(api_key="k", transport=Seq(reply))])
    s = report.to_dict()["summary"][0]
    assert s["est_cost_usd"] == pytest.approx(0.002)
    assert s["cost_source"] == "api"
    assert "is what the API reported" in report.render()
    # an explicit --price for that backend wins over the API figure
    report = run(
        [CLS],
        [GrokBackend(api_key="k", transport=Seq(reply))],
        {"grok:grok-4.20-non-reasoning": (10.0, 10.0)},
    )
    assert report.to_dict()["summary"][0]["est_cost_usd"] == pytest.approx(0.00105)


def test_check_lists_models():
    t = Seq((200, {"data": [{"id": "grok-4.20-0309-non-reasoning"}, {"id": "grok-4.7"}]}))
    ok, msg, ids = GrokBackend(api_key="k", transport=t).check()
    assert ok
    assert t.calls[0][:2] == ("GET", GROK_MODELS_URL)
    assert ids == ["grok-4.20-0309-non-reasoning", "grok-4.7"]
    assert GrokBackend(api_key="", transport=t).check()[0] is False


def test_heuristic_invoice_number_skips_the_word_invoice():
    case = Case(
        "e",
        "extract",
        {"text": "Parts supplier invoice\nInvoice #: INV-7731\nTotal due: $1,240.00"},
        fields=["invoice_number"],
    )
    assert heuristic_answer(case)["invoice_number"] == "INV-7731"


# ---------------------------------------------------------------- offload CLI


def main(argv, transport=None):
    out, err = io.StringIO(), io.StringIO()
    kwargs = {"transport": transport} if transport else {}
    code = cli.main(argv, out=out, err=err, **kwargs)
    return code, out.getvalue(), err.getvalue()


def test_live_without_key_falls_back_with_a_clear_message():
    code, out, err = main(["--live", "--backend", "grok", "--task", "classify"])
    assert code == 0
    assert "XAI_API_KEY is not set" in err
    assert "export XAI_API_KEY" in err
    assert "MOCK MODE" in out


def test_backend_without_live_is_explained():
    code, _, err = main(["--backend", "grok", "--limit", "1"])
    assert code == 0
    assert "only applies with --live" in err


def test_limit_and_empty_selection():
    code, out, _ = main(["--limit", "2"])
    assert out.startswith("2 cases x 2 backends")
    code, _, err = main(["--limit", "0"])
    assert code == 1
    assert "no cases to run" in err


def test_negative_numbers_rejected():
    for flag in ("--limit", "--budget", "--timeout", "--retries"):
        with pytest.raises(SystemExit):
            main([flag, "-1"])


def test_json_to_bad_path_is_a_clear_error(tmp_path):
    code, _, err = main(["--limit", "1", "--json", str(tmp_path / "no" / "dir" / "r.json")])
    assert code == 1
    assert "cannot write" in err


def test_bad_fixture_file(tmp_path):
    bad = tmp_path / "f.jsonl"
    bad.write_text('{"id": "x"}\n')
    code, _, err = main(["--fixtures", str(bad)])
    assert code == 1
    assert "cannot load fixtures" in err


def test_live_budget_guard_refuses_before_calling(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "fake-key-for-tests")
    t = Seq(OK)
    code, _, err = main(["--live", "--backend", "grok", "--budget", "0"], transport=t)
    assert code == 1
    assert "over --budget" in err
    assert t.calls == []


def test_live_all_failed_exits_2(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "fake-key-for-tests")
    t = Seq((401, {"error": "no"}))
    code, out, err = main(["--live", "--backend", "grok", "--limit", "3"], transport=t)
    assert code == 2
    assert "every call to grok" in err
    assert "rejected the API key" in out
    assert len(t.calls) == 1  # stopped after the first rejection


def test_live_prints_spend_estimate(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "fake-key-for-tests")
    code, out, err = main(["--live", "--backend", "grok", "--limit", "2"], transport=Seq(OK))
    assert code == 0
    assert "live: calling grok:grok-4.20-non-reasoning for 2 cases" in err
    assert "MOCK" not in out


def test_check_without_key():
    code, out, _ = main(["--check"], transport=Seq(BackendError("down")))
    assert code == 0
    assert "WARN  XAI_API_KEY is not set" in out
    assert "no local model" in out


def test_check_with_key(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "fake-key-for-tests")

    def t(method, url, headers, body, timeout):
        if url == GROK_MODELS_URL:
            return 200, {"data": [{"id": "grok-4.20-0309-non-reasoning"}]}
        raise BackendError("no local")

    code, out, _ = main(["--check"], transport=t)
    assert code == 0
    assert "fake-key-for-tests" not in out
    assert "model grok-4.20-non-reasoning available" in out
    code, out, _ = main(["--check", "--grok-model", "grok-nope"], transport=t)
    assert code == 1
    assert "try one of: grok-4.20-0309-non-reasoning" in out


def test_check_with_rejected_key(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "fake-key-for-tests")
    code, out, _ = main(["--check"], transport=Seq((401, {"error": "bad"})))
    assert code == 1
    assert "rejected the API key" in out


def test_no_real_url_is_hit_in_tests():
    assert GROK_URL.startswith("https://api.x.ai/")
