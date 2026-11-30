"""All Streamlit rendering. Business rules live in the other frontend modules."""
from __future__ import annotations

import re

import pandas as pd
import streamlit as st

from integration import DEMO, LIVE, get_backends
from integration.factory import MEMBERS

from . import charts, comparison, pipeline, qa
from .catalog import known_companies
from .common import MIN_REPORTS, ContractError, name_key
from .upload_validation import check_batch

TITLE = "Annual Report Intelligence – IT Companies Comparison Platform"
MODE_LABELS = {LIVE: "Live (team modules)", DEMO: "Sample data (UI testing only)"}


def md(text: str) -> str:
    """Neutralise Markdown/LaTeX in text that came from files or backends."""
    return re.sub(r"([\\`*_\[\]()<>#|$~:])", r"\\\1", str(text))


def _table(rows: list[dict]) -> None:
    st.dataframe(pd.DataFrame(rows), hide_index=True)


def render() -> None:
    st.title(TITLE)
    with st.sidebar:
        mode = st.radio("Data mode", [LIVE, DEMO], format_func=MODE_LABELS.get, key="mode")
        st.caption("Live mode never falls back to sample data.")

    backends = get_backends(mode)
    state = st.session_state
    if "live_ws" not in state:
        state["live_ws"] = pipeline.Workspace()
        state["check_cache"] = {}
    if mode == DEMO and "demo_ws" not in state:
        from sample_data.mock_backends import demo_workspace
        state["demo_ws"] = demo_workspace()
    # Separate workspaces: sample and real results can never mix.
    workspace = state["demo_ws"] if mode == DEMO else state["live_ws"]

    if backends.is_mock:
        st.warning("SAMPLE DATA MODE. Companies, figures, pages and answers are fictional and "
                   "do not come from any annual report or from your uploads.")

    tabs = st.tabs(["Overview", "Upload", "Company information", "Comparison dashboard",
                    "Ask questions", "Evidence and sources"])
    with tabs[1]:
        uploaded = render_upload(workspace, backends)
    with tabs[2]:
        render_companies(workspace, backends)
    with tabs[3]:
        render_dashboard(workspace, backends)
    with tabs[4]:
        render_questions(workspace, backends)
    with tabs[5]:
        render_evidence(workspace, backends)
    with tabs[0]:  # filled last so that it reflects this run's changes
        render_overview(workspace, backends, uploaded)


def render_overview(workspace, backends, uploaded: int) -> None:
    st.subheader("Overview")
    st.write("Compare the annual reports of three NSE-listed Indian IT companies and ask "
             "questions that are answered only from those reports, with page citations. "
             f'Anything the reports do not contain is answered: "{qa.NOT_FOUND_MESSAGE}"')
    columns = st.columns(4)
    columns[0].metric("Files uploaded", uploaded)
    columns[1].metric("Reports selected", 0 if backends.is_mock else len(workspace.reports))
    columns[2].metric("Reports extracted", len(workspace.extracted_reports()))
    columns[3].metric("Ready for questions", len(workspace.indexed_reports()))
    if backends.is_mock:
        st.caption("Extraction and readiness counts refer to the fictional sample reports.")

    names = known_companies(workspace.catalog())
    st.markdown("**Companies:** " + (", ".join(md(n) for n in names) if names
                                    else "not available until reports are processed."))
    st.markdown("**Integration status**")
    rows = []
    for key, label in MEMBERS.items():
        if backends.is_mock:
            status = "Simulated"
        else:
            status = "Function found" if backends.available(key) else "Pending integration"
        rows.append({"Module": label, "Status": status, "Details": backends.describe(key)})
    _table(rows)
    if not backends.is_mock and not any(backends.available(k) for k in MEMBERS):
        st.info("No team module is connected yet. Upload validation works now; choose "
                "'Sample data' in the sidebar to try the dashboard and question screens.")


def render_upload(workspace, backends) -> int:
    st.subheader("Annual report upload")
    files = st.file_uploader("Upload at least three annual reports (PDF)", type=["pdf"],
                             accept_multiple_files=True, key="uploads") or []
    cache = st.session_state["check_cache"]
    with st.spinner("Validating files..."):
        checks = check_batch([(f.name, f.getvalue()) for f in files], cache)
    valid = [c for c in checks if c.ok]

    for check in checks:
        if not check.ok:
            st.error(f"{md(check.file_name)}: {md(check.message)}")
        for warning in check.warnings:
            st.warning(f"{md(check.file_name)}: {md(warning)}")
    if not files:
        st.info("No PDF uploaded yet.")
    elif len(valid) < MIN_REPORTS:
        st.warning(f"{len(valid)} valid report(s). At least {MIN_REPORTS} are required.")

    if backends.is_mock:
        if checks:
            _table([{"File": c.file_name, "Uploaded": "Yes",
                     "Validated": "Passed" if c.ok else "Rejected",
                     "Extracted": "Not run (sample mode)", "Indexed": "Not run (sample mode)"}
                    for c in checks])
        st.info("Files are only validated here. Switch to Live mode to process them.")
        return len(files)

    selected = valid
    if len(valid) > MIN_REPORTS:
        by_key = {c.key: c for c in valid}
        # The widget key depends on the options so a changed upload resets it.
        widget = "selection-" + "-".join(sorted(c.sha256[:6] for c in valid))
        # Streamlit drops a widget's state when it is not drawn (sample mode),
        # so the choice is also kept under an ordinary session key.
        if widget not in st.session_state:
            saved = st.session_state.get("saved_selection", {})
            st.session_state[widget] = saved.get(widget, list(by_key))
        chosen = st.multiselect(
            "More than three reports uploaded. Select the reports to include:",
            list(by_key), format_func=lambda k: by_key[k].file_name, key=widget)
        st.session_state["saved_selection"] = {widget: list(chosen)}
        selected = [by_key[k] for k in chosen]
        if len(selected) < MIN_REPORTS:
            st.warning(f"Select at least {MIN_REPORTS} reports.")

    if pipeline.sync_selection(workspace, selected):
        st.session_state.pop("process_messages", None)

    connected = backends.available("member1")
    if not connected:
        st.info("Extraction: " + md(backends.describe("member1")))
    if st.button("Process reports", type="primary",
                 disabled=len(selected) < MIN_REPORTS or not connected):
        with st.spinner("Processing reports. Large reports can take several minutes..."):
            st.session_state["process_messages"] = pipeline.process(workspace, backends)
    for message in st.session_state.get("process_messages", []):
        st.warning(md(message))

    if checks:
        rows = []
        for check in checks:
            report = workspace.reports.get(check.key) if check.ok else None
            if report:
                extracted, indexed = report.extracted, report.indexed
            else:
                extracted = indexed = pipeline.Stage(
                    "Not selected" if check.ok else "Blocked")
            rows.append({
                "File": check.file_name, "Uploaded": "Yes",
                "Validated": "Passed" if check.ok else "Rejected",
                "Extracted": extracted.state, "Indexed / ready": indexed.state,
                "Details": " ".join(filter(None, [None if check.ok else check.message,
                                                  extracted.message, indexed.message])),
            })
        _table(rows)
    return len(files)


def render_companies(workspace, backends) -> None:
    st.subheader("Company information")
    if backends.is_mock:
        st.caption("Fictional sample companies. Not derived from your uploads.")
    if not workspace.reports:
        st.info("No reports selected. Information appears after upload and processing.")
        return
    rows = []
    for report in workspace.reports.values():
        meta = report.metadata
        unknown = "Not identified" if report.extracted.state == pipeline.DONE else "Pending extraction"
        rows.append({
            "Company": meta.get("company") or unknown,
            "Report": report.file_name,
            "Financial year": meta.get("financial_year") or unknown,
            "Reporting period": meta.get("reporting_period") or "Not supplied",
            "Pages": str(report.page_count or "Unknown"),
            "Extraction": report.extracted.state,
        })
    _table(rows)
    for report in workspace.reports.values():
        for warning in report.warnings:
            st.warning(f"{md(report.file_name)}: {md(warning)}")
    done = workspace.extracted_reports()
    companies = [name_key(r.metadata.get("company")) for r in done if r.metadata.get("company")]
    if len(companies) != len(set(companies)):
        st.warning("Two or more reports belong to the same company. The comparison needs three "
                   "different companies.")
    years = {r.metadata.get("financial_year") for r in done} - {None}
    if len(years) > 1:
        st.warning("Financial years differ across reports: " + md(", ".join(sorted(years))))


def render_dashboard(workspace, backends) -> None:
    st.subheader("Comparison dashboard")
    if not backends.available("member3"):
        st.info("Integration unavailable. " + md(backends.describe("member3")))
        return
    extracted = len(workspace.extracted_reports())
    if extracted < MIN_REPORTS:
        st.info(f"{MIN_REPORTS} extracted reports are required for a comparison "
                f"({extracted} ready).")
        return

    metric_key = st.selectbox("Metric", list(comparison.METRICS),
                              format_func=lambda k: comparison.METRICS[k]["label"], key="metric")
    scenario = None
    if backends.is_mock:
        from sample_data.mock_backends import SCENARIOS
        scenario = st.selectbox("Sample scenario", list(SCENARIOS),
                                format_func=SCENARIOS.get, key="scenario")
    cache_key = (metric_key, scenario)
    load = backends.is_mock
    if not backends.is_mock:
        label = "Refresh data" if cache_key in workspace.comparisons else "Load comparison data"
        load = st.button(label, key="load_comparison")
    if load:
        with st.spinner("Requesting comparison data..."):
            workspace.comparisons[cache_key] = backends.compare(
                metric_key, workspace.records(), scenario)
    result = workspace.comparisons.get(cache_key)
    if result is None:
        st.info("Select 'Load comparison data' to fetch this metric.")
        return
    if not result.ok:
        st.error("Comparison data could not be obtained. " + md(result.message))
        return
    try:
        data = comparison.validate_comparison(result.data, metric_key, workspace.catalog())
    except ContractError as exc:
        st.error("The comparison module returned malformed data. " + md(exc))
        return
    except Exception as exc:  # unexpected types must not crash the app
        st.error(f"The comparison module returned malformed data ({type(exc).__name__}).")
        return

    for warning in data.warnings:
        st.warning(md(warning))
    gaps = data.r1_gaps()
    if backends.is_mock:
        st.caption("Sample output does not satisfy any hackathon requirement.")
    elif gaps:
        st.error("Comparison is incomplete: " + md(" ".join(gaps)))
    try:
        figure = charts.build_figure(data, sample=backends.is_mock)
        if figure is None:
            st.info("No chart: there are no usable values with a unit.")
        else:
            st.pyplot(figure)
            if not backends.is_mock and not gaps:
                st.success("Three companies plotted, each with a unit, financial year and source "
                           "page. Verify the values against the cited pages; read any warnings above.")
    except Exception as exc:
        st.error(f"The chart could not be drawn ({type(exc).__name__}). The source table is below.")
    if data.points:
        st.markdown("**Values and sources**")
        _table(comparison.table_rows(data))


def _show_outcome(outcome: qa.QAOutcome) -> None:
    show = {qa.ANSWERED: st.success, qa.NOT_FOUND: st.info,
            qa.PROCESSING_ERROR: st.error, qa.UNAVAILABLE: st.warning}[outcome.status]
    show(f"Status: {outcome.status}")
    if outcome.answer:
        st.markdown(md(outcome.answer))
    if outcome.detail:
        st.markdown(md(outcome.detail))
    for warning in outcome.warnings:
        st.warning(md(warning))
    if outcome.citations:
        st.markdown("**Citations**")
        _table([{"Company": c["company"], "Report": c["report"],
                 "Page": str(c["page"]) if c["page"] else "Not given",
                 "Section": c["section"] or ""} for c in outcome.citations])


def _show_evidence(outcome: qa.QAOutcome) -> None:
    if not outcome.evidence:
        st.caption("No supporting evidence to show.")
    for number, item in enumerate(outcome.evidence, 1):
        source = item["source"]
        if source:
            where = [source["company"], source["report"],
                     f"page {source['page']}" if source["page"] else None, source["section"]]
            label = ", ".join(filter(None, where))
        else:
            label = "source not specified for this passage (see the answer's citations)"
        check = {True: "text found on cited page", False: "NOT matched to cited page",
                 None: "text match not checked"}[item["matched"]]
        st.markdown(f"**Passage {number}** – {md(label)} – *{check}*")
        st.markdown(md(item["text"]))


def render_questions(workspace, backends) -> None:
    st.subheader("Ask questions")
    ready, reason = qa.readiness(workspace, backends)
    if not ready:
        status = "Integration unavailable" if not backends.available("member2") else "Not ready"
        st.warning(f"{status}. {md(reason)}")
    elif reason:
        st.warning(md(reason))

    pending = None
    if backends.is_mock:
        from sample_data.mock_backends import ERROR_QUESTION, SAMPLE_QUESTIONS
        st.caption("The mock only knows these questions; anything else returns 'Not found'.")
        for number, sample in enumerate([*SAMPLE_QUESTIONS, ERROR_QUESTION]):
            if st.button(sample, key=f"sample-{number}"):
                pending = sample

    with st.form("question_form"):
        typed = st.text_input("Your question about the uploaded reports", key="question")
        submitted = st.form_submit_button("Ask", disabled=not ready)
    if submitted:
        pending = typed

    if pending is not None:
        error = qa.validate_question(pending)
        if error:
            st.warning(error)
            return
        with st.spinner("Searching the reports..."):
            workspace.qa_history.append(qa.ask(pending, workspace, backends))
    if workspace.qa_history:
        latest = workspace.qa_history[-1]
        st.markdown(f"**Question:** {md(latest.question)}")
        _show_outcome(latest)


def render_evidence(workspace, backends) -> None:
    st.subheader("Evidence and sources")
    if backends.is_mock:
        st.caption("All evidence in this mode is fictional.")
    if not workspace.qa_history:
        st.info("Ask a question to see its citations and supporting text.")
        return
    for position, outcome in enumerate(reversed(workspace.qa_history)):
        with st.expander(f"{outcome.status}: {md(outcome.question)}", expanded=position == 0):
            _show_outcome(outcome)
            _show_evidence(outcome)
