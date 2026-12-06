import io
import json

import pytest

from offload import cli
from offload.backends import (
    GROK_URL,
    BackendError,
    GrokBackend,
    MockBackend,
    OllamaBackend,
    grok_output_text,
    heuristic_answer,
)
from offload.harness import load_cases, run
from offload.tasks import (
    Case,
    answers_match,
    build_prompt,
    expected_answer,
    normalize,
    parse_json_reply,
)

CLS = Case("c1", "classify", {"subject": "Invoice due", "body": "payment past due"}, "billing")
CHG = Case(
    "g1", "changed", {"before": "Lock - $30 - In stock", "after": "Lock - $25 - In stock"}, True
)
EXT = Case(
    "e1",
    "extract",
    {"text": "Invoice #: A-100 Total $12.50 due 2026-01-31"},
    {"invoice_number": "A-100", "amount": 12.5, "due_date": "2026-01-31"},
    fields=["invoice_number", "amount", "due_date"],
)


class FakeTransport:
    """Records requests and replays canned responses."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append({"method": method, "url": url, "headers": headers, "body": body})
        resp = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(resp, Exception):
            raise resp
        return resp


# ---------------------------------------------------------------- tasks


def test_prompts_mention_inputs():
    assert '"billing"' in build_prompt(CLS)
    assert "payment past due" in build_prompt(CLS)
    assert "BEFORE:" in build_prompt(CHG)
    assert "AFTER:" in build_prompt(CHG)
    assert '"due_date"' in build_prompt(EXT)
    custom = Case("x", "classify", {"body": "b"}, labels=["a", "b"])
    assert '["a", "b"]' in build_prompt(custom)


def test_parse_json_reply_variants():
    assert parse_json_reply('{"label": "spam"}') == {"label": "spam"}
    assert parse_json_reply('```json\n{"label": "spam"}\n```') == {"label": "spam"}
    assert parse_json_reply('Sure! {"changed": false} hope that helps') == {"changed": False}
    assert parse_json_reply("no json here") is None
    assert parse_json_reply("[1, 2]") is None
    assert parse_json_reply("") is None
    assert parse_json_reply("{broken") is None


def test_normalize_and_match():
    assert normalize("classify", {"label": " Billing "}) == "billing"
    assert normalize("classify", {}) is None
    assert normalize("changed", {"changed": "yes"}) is True
    assert normalize("changed", {"changed": 0}) is False
    assert normalize("changed", {}) is None
    got = normalize(
        "extract", {"invoice_number": "A-100", "amount": "$12.50", "due_date": "2026-01-31"}, EXT
    )
    assert answers_match("extract", got, expected_answer(EXT))
    assert normalize("extract", {"amount": "1,240.00"})["amount"] == 1240.0
    assert not answers_match("classify", None, None)
    assert normalize("classify", None) is None
    with pytest.raises(ValueError):
        normalize("nope", {})


def test_number_only_invoice_ids_stay_text():
    # Regression: "Invoice no. 5521" used to normalize to 5521.0, so reports
    # showed a float and "J-0098" vs "0098"-style IDs lost their zeros.
    got = normalize("extract", {"invoice_number": "5521", "amount": "215.75"})
    assert got == {"amount": 215.75, "invoice_number": "5521"}
    assert normalize("extract", {"invoice_number": 5521})["invoice_number"] == "5521"
    assert normalize("extract", {"invoice_number": 5521.0})["invoice_number"] == "5521"
    assert normalize("extract", {"invoice_number": "0098"})["invoice_number"] == "0098"
    assert normalize("extract", {"po_number": " PO-12 "})["po_number"] == "po-12"
    assert normalize("extract", {"order_total": "$9.50"})["order_total"] == 9.5
    assert normalize("extract", {"invoice_amount": "1,000"})["invoice_amount"] == 1000.0
    assert normalize("extract", {"invoice_number": None})["invoice_number"] is None
    # A model that answers with a JSON number still matches the text fixture.
    case = next(c for c in load_cases(cli.default_fixtures()) if c.id == "ext-03")
    reply = {"invoice_number": 5521, "amount": 215.75, "due_date": "2026-04-30"}
    assert answers_match("extract", normalize("extract", reply, case), expected_answer(case))
    assert expected_answer(case)["invoice_number"] == "5521"


def test_case_validation():
    with pytest.raises(ValueError, match="unknown task"):
        Case.from_dict({"id": "x", "task": "translate"})
    assert expected_answer(Case("x", "classify", {})) is None


def test_bundled_fixtures_load():
    cases = load_cases(cli.default_fixtures())
    assert len(cases) >= 15
    assert {c.task for c in cases} == {"classify", "changed", "extract"}
    assert all(c.expected is not None for c in cases)


def test_load_cases_errors(tmp_path):
    bad = tmp_path / "bad.jsonl"
    bad.write_text('{"id": "a", "task": "classify"}\n{"id": "a", "task": "classify"}\n')
    with pytest.raises(ValueError, match="duplicate"):
        load_cases(bad)
    bad.write_text("{not json\n")
    with pytest.raises(ValueError, match="bad.jsonl:1"):
        load_cases(bad)


# ---------------------------------------------------------------- backends


def test_heuristics():
    assert heuristic_answer(CLS) == {"label": "billing"}
    assert heuristic_answer(CHG)["changed"] is True
    same = Case("s", "changed", {"before": "x $5 in stock", "after": "x $5 In Stock (2 reviews)"})
    assert heuristic_answer(same)["changed"] is False
    assert heuristic_answer(EXT) == {
        "invoice_number": "A-100",
        "amount": 12.5,
        "due_date": "2026-01-31",
    }
    other = Case("o", "extract", {"text": "nothing"}, fields=["vendor"])
    assert heuristic_answer(other) == {"vendor": None}


def test_mock_backends_are_offline_and_simulated():
    ref = MockBackend("ref", style="reference")
    heur = MockBackend("heur")
    assert json.loads(ref.run(CLS).text) == {"label": "billing"}
    assert json.loads(ref.run(EXT).text)["invoice_number"] == "A-100"
    r = heur.run(CHG)
    assert r.latency_ms > 0
    assert r.input_tokens > 0
    assert ref.mock
    assert heur.mock


def test_ollama_request_and_parse():
    t = FakeTransport(
        [
            (
                200,
                {
                    "message": {"content": '{"label": "billing"}'},
                    "prompt_eval_count": 50,
                    "eval_count": 7,
                },
            )
        ]
    )
    b = OllamaBackend("http://127.0.0.1:9999/", "tiny-model", transport=t)
    res = b.run(CLS)
    call = t.calls[0]
    assert call["url"] == "http://127.0.0.1:9999/api/chat"
    assert call["body"]["model"] == "tiny-model"
    assert call["body"]["stream"] is False
    assert call["body"]["format"] == "json"
    assert call["body"]["messages"][0]["role"] == "system"
    assert (res.text, res.input_tokens, res.output_tokens, res.error) == (
        '{"label": "billing"}',
        50,
        7,
        "",
    )
    assert b.name == "local:tiny-model"


def test_ollama_env_defaults(monkeypatch):
    monkeypatch.setenv("OFFLOAD_LOCAL_URL", "http://10.0.0.5:11434")
    monkeypatch.setenv("OFFLOAD_LOCAL_MODEL", "m")
    b = OllamaBackend(transport=FakeTransport([(200, {})]))
    assert (b.base_url, b.model) == ("http://10.0.0.5:11434", "m")


def test_ollama_availability_and_errors():
    assert OllamaBackend(transport=FakeTransport([(200, {"models": []})])).available()
    assert not OllamaBackend(transport=FakeTransport([BackendError("down")])).available()
    res = OllamaBackend(
        transport=FakeTransport([(500, {"error": "oom"})]), sleep=lambda s: None
    ).run(CLS)
    assert "HTTP 500" in res.error
    res = OllamaBackend(
        transport=FakeTransport([BackendError("refused")]), sleep=lambda s: None
    ).run(CLS)
    assert res.error == "refused"


def test_grok_request_shape():
    reply = {
        "output": [
            {
                "type": "message",
                "content": [
                    {"type": "output_text", "text": '{"changed": true, "summary": "price drop"}'}
                ],
            }
        ],
        "usage": {"input_tokens": 120, "output_tokens": 15},
    }
    t = FakeTransport([(200, reply)])
    b = GrokBackend(api_key="test-key-not-real", transport=t)
    res = b.run(CHG)
    call = t.calls[0]
    assert call["method"] == "POST"
    assert call["url"] == GROK_URL == "https://api.x.ai/v1/responses"
    assert call["headers"]["Authorization"] == "Bearer test-key-not-real"
    assert call["body"]["model"] == "grok-4.20-non-reasoning"
    assert call["body"]["input"][1]["role"] == "user"
    assert call["body"]["store"] is False
    assert (res.input_tokens, res.output_tokens) == (120, 15)
    assert normalize("changed", parse_json_reply(res.text)) is True
    assert "test-key" not in repr(b)


def test_grok_key_from_env_only(monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    b = GrokBackend(transport=FakeTransport([(200, {})]))
    assert not b.available()
    assert b.run(CLS).error == "XAI_API_KEY is not set"
    monkeypatch.setenv("XAI_API_KEY", "env-key")
    assert GrokBackend(transport=FakeTransport([(200, {})])).available()


def test_grok_errors():
    b = GrokBackend(api_key="k", transport=FakeTransport([(401, {"error": "bad key"})]))
    assert "HTTP 401" in b.run(CLS).error
    b = GrokBackend(
        api_key="k", transport=FakeTransport([BackendError("timeout")]), sleep=lambda s: None
    )
    assert b.run(CLS).error == "timeout"


def test_grok_output_text_variants():
    assert grok_output_text({"output_text": "hi"}) == "hi"
    assert (
        grok_output_text(
            {"output": ["junk", {"content": [{"type": "text", "text": "a"}, {"type": "refusal"}]}]}
        )
        == "a"
    )
    assert grok_output_text({}) == ""


# ---------------------------------------------------------------- harness


def test_harness_metrics():
    cases = [CLS, CHG, EXT]
    a = MockBackend("a", style="reference")

    class Wrong(MockBackend):
        def run(self, case):
            r = super().run(case)
            if case.task == "classify":
                r.text = '{"label": "spam"}'
            return r

    b = Wrong("b")
    report = run(cases, [a, b], {"a": (1.0, 1.0)})
    assert report.accuracy(a) == (3, 3)
    assert report.accuracy(b) == (2, 3)
    assert report.agreement(a, b) == (2, 3)
    assert report.agreement(a, b, "classify") == (0, 1)
    assert [r.case.id for r in report.disagreements()] == ["c1"]
    assert report.cost(a) > 0
    assert report.cost(b) == 0
    rec = "\n".join(report.recommend())
    assert "classify: keep on the stronger model" in rec
    assert "changed: offload" in rec
    d = report.to_dict()
    assert d["summary"][0]["accuracy"] == [3, 3]
    assert d["agreement"][0]["agree"] == [2, 3]
    text = report.render()
    assert "MOCK MODE" in text
    assert "disagreements:" in text


def test_harness_errors_count_as_misses():
    t = FakeTransport([(500, {"error": "x"})])
    grok = GrokBackend(api_key="k", transport=t, sleep=lambda s: None)
    report = run([CLS], [grok, MockBackend("m")])
    assert report.to_dict()["summary"][0]["errors"] == 1
    assert report.accuracy(report.backends[0]) == (0, 1)
    assert "PARTLY MOCK: m simulated" in report.render()
    assert len(t.calls) == 3  # first try plus two retries


def test_recommend_uses_agreement_without_expected():
    c = Case("n", "classify", {"body": "invoice payment"})
    report = run([c], [MockBackend("a"), MockBackend("b", style="reference")], {"b": (1.0, 1.0)})
    assert "agreement with b" in report.recommend()[0]
    assert run([c], [MockBackend("solo")]).recommend() == []
    with pytest.raises(ValueError):
        run([c], [])


# ---------------------------------------------------------------- cli


def test_cli_mock_mode(tmp_path):
    out, err = io.StringIO(), io.StringIO()
    path = tmp_path / "r.json"
    assert cli.main(["--json", str(path)], out=out, err=err) == 0
    text = out.getvalue()
    assert "MOCK MODE" in text
    assert "mock-local" in text
    assert "mock-grok" in text
    assert "recommendation" in text
    data = json.loads(path.read_text())
    assert len(data["cases"]) >= 15


def test_cli_task_filter_and_price():
    out = io.StringIO()
    cli.main(["--task", "changed", "--price", "mock-grok=0,0"], out=out, err=io.StringIO())
    text = out.getvalue()
    assert "classify" not in text.split("agreement by task:")[1].split("\n")[1]
    assert "$   0.0000" in text


def test_cli_live_without_anything_falls_back(monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    out, err = io.StringIO(), io.StringIO()
    t = FakeTransport([BackendError("no server")])
    assert cli.main(["--live"], out=out, err=err, transport=t) == 0
    assert "no local model" in err.getvalue()
    assert "XAI_API_KEY is not set" in err.getvalue()
    assert "MOCK MODE" in out.getvalue()


def test_cli_live_uses_real_backends_with_fake_transport(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "fake-key-for-tests")

    def transport(method, url, headers, body, timeout):
        if url.endswith("/api/tags"):
            return 200, {"models": []}
        if url.endswith("/api/chat"):
            return 200, {"message": {"content": '{"label": "sales", "changed": false}'}}
        assert url == GROK_URL
        return 200, {"output_text": '{"label": "sales", "changed": false}'}

    out = io.StringIO()
    assert (
        cli.main(["--live", "--task", "classify"], out=out, err=io.StringIO(), transport=transport)
        == 0
    )
    text = out.getvalue()
    assert "MOCK MODE" not in text
    assert "local:" in text
    assert "grok:grok-4.20-non-reasoning" in text


def test_cli_live_single_backend(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "k")
    t = FakeTransport([(200, {"output_text": '{"label": "sales"}'})])
    out = io.StringIO()
    cli.main(
        ["--live", "--backend", "grok", "--task", "classify"],
        out=out,
        err=io.StringIO(),
        transport=t,
    )
    assert all(c["url"] == GROK_URL for c in t.calls)
    assert "1 backends" in out.getvalue()


def test_cli_errors(tmp_path):
    err = io.StringIO()
    assert (
        cli.main(["--fixtures", str(tmp_path / "missing.jsonl")], out=io.StringIO(), err=err) == 1
    )
    empty = tmp_path / "empty.jsonl"
    empty.write_text("# nothing\n")
    assert cli.main(["--fixtures", str(empty)], out=io.StringIO(), err=io.StringIO()) == 1
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["--price", "bad"])
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["--price", "x=a,b"])


def test_urllib_transport_rejects_non_http():
    from offload.backends import urllib_transport

    with pytest.raises(BackendError):
        urllib_transport("GET", "file:///etc/passwd", {}, None, 1)


def test_urllib_transport_unreachable():
    from offload.backends import urllib_transport

    with pytest.raises(BackendError):
        urllib_transport("GET", "http://127.0.0.1:9/api/tags", {}, None, 0.5)


def test_render_shows_only_differing_extract_fields():
    class OffByOne(MockBackend):
        def run(self, case):
            r = super().run(case)
            data = json.loads(r.text)
            data["invoice_number"] = "WRONG"
            r.text = json.dumps(data)
            return r

    report = run([EXT], [MockBackend("ref", style="reference"), OffByOne("bad", style="reference")])
    line = [x for x in report.render().splitlines() if x.strip().startswith("e1")][0]
    assert '"invoice_number": "wrong"' in line
    assert "amount" not in line
