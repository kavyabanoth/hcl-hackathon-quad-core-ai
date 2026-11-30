import pytest

from frontend import qa
from frontend.common import NOT_FOUND_MESSAGE
from sample_data.mock_backends import ERROR_QUESTION, DemoBackends, demo_workspace

QUESTION_A = "What was Sample Company A's revenue in FY2024-25?"
CITE = {"company": "Sample Company A", "report": "SAMPLE_Report_A.pdf", "page": 11}


@pytest.fixture
def demo():
    return demo_workspace(), DemoBackends()


def ask(demo, question):
    return qa.ask(question, *demo)


def validate(demo, **changes):
    response = {"status": "answered", "answer": "Some answer.", "citations": [dict(CITE)],
                "evidence": [], **changes}
    return qa.validate_response(response, demo[0].catalog())


@pytest.mark.parametrize("test_id, question", [
    ("Q01", QUESTION_A),
    ("Q02", "How many employees did Sample Company B have?"),
    ("Q03", "What was Sample Company A's employee attrition?"),
])
def test_Q01_to_Q03_answerable_sample_questions(demo, test_id, question):
    outcome = ask(demo, question)
    assert outcome.status == qa.ANSWERED and outcome.citations
    assert outcome.evidence[0]["matched"] is True


@pytest.mark.parametrize("question", [
    "What was Sample Company C's employee attrition?",       # Q04 absent
    "What happened in the news about Sample Company A?",     # Q05 external news
    "What will Sample Company A's share price be next year?",  # Q12 judge-style
    "How good is it?",                                       # Q11 ambiguous
])
def test_Q04_Q05_Q11_Q12_unanswerable_is_not_found(demo, question):
    outcome = ask(demo, question)
    assert (outcome.status, outcome.answer, outcome.citations) == (
        qa.NOT_FOUND, NOT_FOUND_MESSAGE, [])


def test_Q06_citation_for_unuploaded_company_is_withheld(demo):
    outcome = validate(demo, citations=[dict(CITE, company="Unuploaded Corp")])
    assert outcome.status == qa.PROCESSING_ERROR and outcome.answer == ""


@pytest.mark.parametrize("question", ["", "   \n\t", None, "x" * 1001])
def test_Q07_invalid_question_gets_validation_message(question):
    assert qa.validate_question(question)


@pytest.mark.parametrize("citations", [[], None, "page 3", [{}], ["text"]])
def test_Q08_answer_without_citation_is_withheld(demo, citations):
    outcome = validate(demo, citations=citations)
    assert outcome.status == qa.PROCESSING_ERROR and outcome.answer == ""


@pytest.mark.parametrize("change", [
    {"page": 0}, {"page": 101}, {"page": "x"}, {"page": None},
    {"report": "SAMPLE_Report_B.pdf"}, {"company": "Sample Company B"}, {"report": ""},
])
def test_Q08_invalid_citation_is_withheld(demo, change):
    assert validate(demo, citations=[dict(CITE, **change)]).status == qa.PROCESSING_ERROR


def test_section_only_citation_is_allowed_with_warning(demo):
    outcome = validate(demo, citations=[dict(CITE, page=None, section="MD&A")])
    assert outcome.status == qa.ANSWERED and any("no page" in w for w in outcome.warnings)


def test_Q09_multiple_citations_are_all_kept(demo):
    second = {"company": "Sample Company B", "report": "SAMPLE_Report_B.pdf", "page": 13}
    assert len(validate(demo, citations=[CITE, second]).citations) == 2


def test_Q09_partly_invalid_citations_are_flagged(demo):
    outcome = validate(demo, citations=[CITE, dict(CITE, page=999)])
    assert len(outcome.citations) == 1
    assert any("rejected" in w for w in outcome.warnings)


def test_Q10_backend_error_is_not_reported_as_not_found(demo):
    outcome = ask(demo, ERROR_QUESTION)
    assert outcome.status == qa.PROCESSING_ERROR and outcome.answer == ""


@pytest.mark.parametrize("response", [
    None, "text", [], {}, {"status": "ok", "answer": "x"},
    {"status": "answered", "answer": "  "}, {"status": "error", "error": "LLM unavailable"},
])
def test_Q10_malformed_responses_are_processing_errors(demo, response):
    assert qa.validate_response(response, demo[0].catalog()).status == qa.PROCESSING_ERROR


@pytest.mark.parametrize("changes", [
    {"answer": "It was probably 500 crore."},
    {"answer": "LLM request failed: timeout"},
    {"answer": "", "error": "LLM timeout"},
])
def test_Q10_failure_disguised_as_not_found_is_an_error(demo, changes):
    outcome = validate(demo, status="not_found", **changes)
    assert outcome.status == qa.PROCESSING_ERROR and outcome.answer == ""
    assert "500" not in outcome.detail


def test_answered_status_with_not_found_text_becomes_not_found(demo):
    outcome = validate(demo, answer="Not found in the reports. But I guess 5.")
    assert outcome.status == qa.NOT_FOUND and outcome.answer == NOT_FOUND_MESSAGE


def test_insufficient_evidence_is_not_found(demo):
    assert validate(demo, status="insufficient_evidence").status == qa.NOT_FOUND


def test_evidence_absent_from_cited_page_is_flagged(demo):
    outcome = validate(demo, evidence=["An invented sentence."])
    assert outcome.evidence[0]["matched"] is False
    assert any("could not be matched" in w for w in outcome.warnings)


def test_misspelled_company_in_citation_is_rejected(demo):
    outcome = validate(demo, citations=[dict(CITE, company="Sampel Company A")])
    assert outcome.status == qa.PROCESSING_ERROR


def test_singular_not_found_wording_is_not_an_answer(demo):
    assert validate(demo, answer="Not found in the report.").status == qa.NOT_FOUND


@pytest.mark.parametrize("changes", [
    {"status": 10**5000},
    {"citations": [dict(CITE, page=10**5000)]},
    {"status": "not_found", "answer": None, "citations": object()},
])
def test_odd_types_do_not_crash(demo, changes):
    assert validate(demo, **changes).status in {qa.PROCESSING_ERROR, qa.NOT_FOUND}


def test_numpy_page_numbers_are_accepted(demo):
    import numpy as np
    assert validate(demo, citations=[dict(CITE, page=np.int64(11))]).status == qa.ANSWERED


@pytest.mark.parametrize("company", ["Unuploaded Corp", "Sample Company A"])
def test_unidentified_report_cannot_vouch_for_a_company(demo, company):
    catalog = demo[0].catalog()
    catalog[2].company = None
    response = {"status": "answered", "answer": "x", "citations": [
        {"company": company, "report": "SAMPLE_Report_C.pdf", "page": 15}]}
    assert qa.validate_response(response, catalog).status == qa.PROCESSING_ERROR


def test_evidence_with_rejected_source_is_dropped(demo):
    outcome = validate(demo, evidence=[{"text": "x", **dict(CITE, company="Sample Company B")}])
    assert outcome.evidence == []
