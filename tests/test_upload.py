from frontend import pipeline
from frontend.upload_validation import check_batch, check_file

from .conftest import (FakeTeam, encrypt_pdf, files, make_pdf, make_scanned_pdf, processed)


def test_U01_three_valid_pdfs_are_accepted_and_processed(connect, live):
    connect()
    workspace, messages = processed(live)
    assert messages == []
    assert len(workspace.extracted_reports()) == len(workspace.indexed_reports()) == 3


def test_U02_one_pdf_does_not_start_processing(connect, live):
    team = connect()
    workspace, messages = processed(live, count=1)
    assert "At least 3" in messages[0] and team.calls["extract"] == 0


def test_U03_two_pdfs_do_not_start_processing(connect, live):
    team = connect()
    workspace, messages = processed(live, count=2)
    assert "At least 3" in messages[0] and team.calls["extract"] == 0


def test_U04_more_than_three_pdfs_are_all_processed(connect, live):
    connect()
    workspace, _ = processed(live, count=4)
    assert len(workspace.indexed_reports()) == 4


def test_U05_non_pdf_is_rejected():
    assert check_file("notes.txt", b"hello").code == "not_pdf_extension"


def test_U05_renamed_non_pdf_is_rejected():
    assert check_file("fake.pdf", b"PK\x03\x04 zip content").code == "not_pdf_content"


def test_U06_duplicate_content_under_other_name_is_detected():
    data = make_pdf("same")
    results = check_batch([("a.pdf", data), ("b.pdf", data)])
    assert [r.ok for r in results] == [True, False]
    assert results[1].code == "duplicate"


def test_U06_same_name_with_different_content_is_rejected():
    results = check_batch([("a.pdf", make_pdf("one")), ("A.pdf", make_pdf("two"))])
    assert results[1].code == "name_conflict"


def test_U07_empty_file_is_rejected():
    assert check_file("empty.pdf", b"").code == "empty"


def test_U08_corrupt_pdf_is_rejected():
    assert check_file("broken.pdf", b"%PDF-1.7\n this is not a real pdf").ok is False


def test_U08_truncated_pdf_does_not_crash():
    result = check_file("cut.pdf", make_pdf("x", 3)[:200])
    assert result.ok is False


def test_U09_scanned_pdf_is_rejected_with_advice():
    result = check_file("scan.pdf", make_scanned_pdf())
    assert result.code == "no_text" and "machine-readable" in result.message


def test_U09_password_protected_pdf_is_rejected():
    result = check_file("locked.pdf", encrypt_pdf(make_pdf("x"), "secret"))
    assert result.code == "password"


def test_U09_owner_restricted_pdf_without_open_password_is_accepted():
    assert check_file("restricted.pdf", encrypt_pdf(make_pdf("x"), "")).ok


def test_large_file_over_limit_is_rejected(monkeypatch):
    from frontend import upload_validation
    monkeypatch.setattr(upload_validation, "MAX_FILE_MB", 0.0001)
    assert check_file("big.pdf", make_pdf("x")).code == "too_large"


def test_U10_reprocessing_same_reports_does_not_repeat_work(connect, live):
    team = connect()
    workspace, _ = processed(live)
    pipeline.process(workspace, live)  # repeated button click
    assert team.calls == {"extract": 3, "index": 1}


def test_U10_replacing_a_report_invalidates_index_and_answers(connect, live):
    team = connect()
    workspace, _ = processed(live)
    workspace.qa_history.append("old answer")
    new_files = files(2) + [("report_3.pdf", make_pdf("revised report"))]
    assert pipeline.sync_selection(workspace, check_batch(new_files))
    assert not workspace.qa_history and not workspace.indexed_reports()
    pipeline.process(workspace, live)
    assert team.calls == {"extract": 4, "index": 2}


def test_one_failed_report_blocks_indexing_then_retry_works(connect, live):
    team = FakeTeam()
    team.fail_files.add("report_2.pdf")
    connect(team=team)
    workspace, messages = processed(live)
    assert [r.extracted.state for r in workspace.reports.values()] == ["Done", "Failed", "Done"]
    assert team.calls["index"] == 0 and any("indexing was not started" in m for m in messages)
    team.fail_files.clear()
    pipeline.process(workspace, live)
    assert len(workspace.indexed_reports()) == 3


def test_index_response_listing_only_some_reports(connect, live):
    class Partial(FakeTeam):
        def index(self, records):
            return {"status": "indexed", "indexed_reports": ["report_1.pdf"]}
    connect(team=Partial())
    workspace, _ = processed(live)
    assert [r.indexed.state for r in workspace.reports.values()] == ["Done", "Failed", "Failed"]


def test_without_indexer_readiness_is_not_reported_as_success(connect, live):
    connect("extract", "answer")
    workspace, _ = processed(live)
    assert {r.indexed.state for r in workspace.reports.values()} == {"Not reported"}
    assert not workspace.indexed_reports()


def test_rejected_file_does_not_make_a_later_valid_copy_a_duplicate():
    data = make_pdf("x")
    assert [r.ok for r in check_batch([("a.txt", data), ("a.pdf", data)])] == [False, True]
