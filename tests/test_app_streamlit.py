"""Tests against REAL Streamlit. Skipped when Streamlit is not installed."""
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def start():
    app = AppTest.from_file(APP, default_timeout=60)
    app.run()
    assert not app.exception
    return app


def sample_mode():
    app = start()
    app.sidebar.radio[0].set_value("demo").run()
    assert not app.exception
    return app


def test_app_starts_in_live_mode():
    assert start().sidebar.radio[0].value == "live"


def test_sample_answer_is_shown():
    app = sample_mode()
    app.button(key="sample-0").click().run()
    assert not app.exception
    assert any("Answered" in s.value for s in app.success)


def test_typed_blank_question_shows_validation():
    app = sample_mode()
    app.text_input(key="question").input("   ")
    next(b for b in app.button if b.label == "Ask").click().run()
    assert not app.exception
    assert any("Enter a question" in w.value for w in app.warning)


@pytest.mark.parametrize("scenario", ["complete", "unit_mismatch", "empty"])
def test_dashboard_scenarios(scenario):
    app = sample_mode()
    app.selectbox(key="scenario").set_value(scenario).run()
    assert not app.exception
