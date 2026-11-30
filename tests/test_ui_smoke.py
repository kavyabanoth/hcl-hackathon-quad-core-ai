"""Run the view code against the stub (see streamlit_stub.py for its limits)."""
import importlib
import sys

import pytest

import frontend
from sample_data.mock_backends import ERROR_QUESTION, SAMPLE_QUESTIONS, SCENARIOS

from . import streamlit_stub
from .conftest import files


@pytest.fixture
def run(monkeypatch):
    def _run(**kwargs):
        st = streamlit_stub.build(**kwargs)
        monkeypatch.setitem(sys.modules, "streamlit", st)
        sys.modules.pop("frontend.views", None)
        importlib.import_module("frontend.views").render()
        return st
    yield _run
    sys.modules.pop("frontend.views", None)
    if hasattr(frontend, "views"):
        del frontend.views


def messages(st, kind):
    return [str(value) for shown, value in st.shown if shown == kind]


def test_live_start_shows_pending_integration(run):
    st = run()
    assert any("No PDF uploaded" in m for m in messages(st, "info"))
    assert any("Integration unavailable" in m for m in messages(st, "info"))
    assert not messages(st, "pyplot")


def test_live_upload_and_process_with_test_doubles(run, connect):
    connect()
    st = run(files=files(), clicks=["Process reports", "load_comparison", "Ask"],
             values={"question": "What was the revenue?"})
    assert messages(st, "pyplot")
    assert any("Status: Answered" in m for m in messages(st, "success"))
    assert not messages(st, "error")


def test_live_empty_question_validation(run, connect):
    connect()
    st = run(files=files(), clicks=["Process reports", "Ask"], values={"question": "   "})
    assert "Enter a question first." in messages(st, "warning")


@pytest.mark.parametrize("scenario", list(SCENARIOS))
@pytest.mark.parametrize("metric", ["revenue", "operating_margin", "headcount", "attrition"])
def test_sample_dashboard_every_scenario(run, scenario, metric):
    st = run(values={"mode": "demo", "scenario": scenario, "metric": metric})
    assert any("SAMPLE DATA MODE" in m for m in messages(st, "warning"))
    assert bool(messages(st, "pyplot")) == (scenario != "empty")


@pytest.mark.parametrize("number", range(len(SAMPLE_QUESTIONS) + 1))
def test_sample_question_buttons(run, number):
    st = run(values={"mode": "demo"}, clicks=[f"sample-{number}"])
    shown = [m for kind in ("success", "info", "error") for m in messages(st, kind)]
    expected = ("Answered" if number < 3 else
                "Not found" if number < len(SAMPLE_QUESTIONS) else "Processing error")
    assert f"Status: {expected}" in shown, (ERROR_QUESTION, shown)


def test_switching_modes_keeps_results_separate(run, connect):
    session = {}
    run(session=session, values={"mode": "demo"}, clicks=["sample-0"])
    assert len(session["demo_ws"].qa_history) == 1
    assert not session["live_ws"].qa_history and not session["live_ws"].reports


def test_upload_errors_are_shown(run):
    st = run(files=[("empty.pdf", b"")])
    assert any("empty" in m for m in messages(st, "error"))


def test_report_selection_survives_mode_switch(run, connect):
    connect()
    session, four = {}, files(4)
    run(session=session, files=four, values={"multi": [0, 1, 3]})
    chosen = set(session["live_ws"].reports)
    run(session=session, files=four, values={"mode": "demo"})
    for key in [k for k in session if k.startswith("selection-")]:
        del session[key]  # what Streamlit does to a widget that was not drawn
    run(session=session, files=four)
    assert len(chosen) == 3 and set(session["live_ws"].reports) == chosen
