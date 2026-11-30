"""Integration paths, exercised with test doubles through the real adapters.

Passing here does NOT mean a teammate's module is integrated.
"""
import time

import pytest

from frontend import pipeline, qa
from frontend.comparison import validate_comparison
from integration import config, get_backends
from integration.base import Target, call, describe_error

from .conftest import COMPANIES, FakeTeam, processed


def test_I01_member1_output_is_displayed_metadata(connect, live):
    connect("extract")
    workspace, _ = processed(live)
    assert [r.metadata["company"] for r in workspace.reports.values()] == COMPANIES


def test_I02_member2_answer_and_citation(connect, live):
    connect("extract", "index", "answer")
    workspace, _ = processed(live)
    outcome = qa.ask("What was the revenue?", workspace, live)
    assert outcome.status == qa.ANSWERED and outcome.citations[0]["page"] == 1


def test_I03_member3_comparison(connect, live):
    connect("extract", "compare")
    workspace, _ = processed(live)
    result = live.compare("revenue", workspace.records())
    data = validate_comparison(result.data, "revenue", workspace.catalog())
    assert data.r1_gaps() == []


def test_I04_member1_unavailable(live):
    workspace, messages = processed(live)
    assert not live.available("member1")
    assert {r.extracted.state for r in workspace.reports.values()} == {"Awaiting integration"}
    assert messages


def test_I05_member2_unavailable(connect, live):
    connect("extract")
    workspace, _ = processed(live)
    outcome = qa.ask("What was the revenue?", workspace, live)
    assert outcome.status == qa.UNAVAILABLE and outcome.answer == ""
    assert {r.indexed.state for r in workspace.reports.values()} == {"Awaiting integration"}


def test_I06_member3_unavailable(live):
    assert not live.available("member3")
    assert live.compare("revenue", []).kind == "unavailable"


@pytest.mark.parametrize("bad", [None, "oops", [], [{"page": "x"}], [{"page": 1}], 42])
def test_I07_malformed_extraction_marks_report_failed(connect, live, bad):
    class Bad(FakeTeam):
        def extract(self, file_name, data):
            return bad
    connect(team=Bad())
    workspace, _ = processed(live)
    assert {r.extracted.state for r in workspace.reports.values()} == {"Failed"}


@pytest.mark.parametrize("bad", [None, {}, {"status": "indexed"}, "indexed"])
def test_I07_malformed_index_response_is_not_ready(connect, live, bad):
    class Bad(FakeTeam):
        def index(self, records):
            return bad
    connect(team=Bad())
    workspace, _ = processed(live)
    assert not workspace.indexed_reports() and not qa.readiness(workspace, live)[0]


def test_I07_missing_module(monkeypatch):
    result = call(Target("module_that_does_not_exist", "run"))
    assert result.kind == "unavailable" and "not found" in result.message


@pytest.mark.parametrize("source, expected", [
    ("import some_missing_dependency_xyz\n", "missing dependency"),
    ("def broken(:\n", "failed"),
    ("import sys\nsys.exit(1)\n", "SystemExit"),
    ("def other(): pass\n", "renamed"),
])
def test_I07_import_problems_are_reported(tmp_path, monkeypatch, source, expected):
    name = f"teammate_case_{expected.split()[0]}"
    (tmp_path / f"{name}.py").write_text(source)
    monkeypatch.syspath_prepend(str(tmp_path))
    result = call(Target(name, "run"))
    assert result.kind == "unavailable" and expected in result.message


def test_I07_signature_change_is_an_error(connect, monkeypatch, live):
    connect("answer")
    monkeypatch.setattr(config, "MEMBER2_ANSWER",
                        Target("fake_team_module", "answer", 5))
    import sys
    sys.modules["fake_team_module"].answer = lambda question, top_k: None
    result = live.answer("q")
    assert result.kind == "error" and "TypeError" in result.message


@pytest.mark.parametrize("error", [ConnectionError("network down"),
                                   KeyError("API_KEY"), SystemExit(1)])
def test_I07_backend_exceptions_become_processing_errors(connect, live, error):
    class Bad(FakeTeam):
        def answer(self, question):
            raise error
    connect(team=Bad())
    workspace, _ = processed(live)
    assert qa.ask("revenue?", workspace, live).status == qa.PROCESSING_ERROR


def test_I07_timeout(connect, live):
    class Slow(FakeTeam):
        def answer(self, question):
            time.sleep(1)
    connect(team=Slow(), timeout=0.1)
    assert live.answer("q").kind == "timeout"


def test_not_implemented_stub_is_unavailable(connect, live):
    class Stub(FakeTeam):
        def answer(self, question):
            raise NotImplementedError
    connect(team=Stub())
    assert live.answer("q").kind == "unavailable"


def test_secrets_are_redacted_from_errors():
    message = describe_error(RuntimeError("bad key sk-abcdefgh12345678 api_key=hunter2"))
    assert "sk-abc" not in message and "hunter2" not in message


def test_I08_live_mode_rejects_sample_tagged_payloads(connect, live):
    class Leaky(FakeTeam):
        def compare(self, metric_key, records):
            return get_backends("demo").compare(metric_key, records).data
    connect(team=Leaky())
    result = live.compare("revenue", [])
    assert result.kind == "error" and "mock" in result.message


def test_I08_live_mode_never_falls_back_to_sample_data(connect, live):
    class Failing(FakeTeam):
        def compare(self, metric_key, records):
            raise RuntimeError("boom")
    connect(team=Failing())
    result = live.compare("revenue", [])
    assert result.kind == "error" and result.data is None


def test_I08_sample_mode_refuses_real_files():
    assert not get_backends("demo").extract("my_real_report.pdf", b"x").ok


def test_I09_end_to_end_with_test_doubles(connect, live):
    connect()
    workspace, messages = processed(live)
    assert messages == []
    assert qa.ask("What was the revenue?", workspace, live).status == qa.ANSWERED
    assert qa.ask("What is the share price?", workspace, live).status == qa.NOT_FOUND
    data = validate_comparison(live.compare("revenue", workspace.records()).data,
                               "revenue", workspace.catalog())
    assert data.r1_gaps() == []


def test_unidentified_company_and_year_are_not_invented(connect, live):
    class Anonymous(FakeTeam):
        def extract(self, file_name, data):
            return {"page": 1, "text": "Some text without metadata."}
    connect(team=Anonymous())
    workspace, _ = processed(live)
    report = next(iter(workspace.reports.values()))
    assert report.metadata["company"] is None and report.metadata["financial_year"] is None
    assert any("not identified" in w for w in report.warnings)
