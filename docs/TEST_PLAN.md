# Test plan and results

Run: `python -m pytest -rs`

**Last run (Member 4 build workspace, no Streamlit installed):
185 passed, 1 module skipped (`tests/test_app_streamlit.py`).**

Result key:
- **Pass** – automated logic test passed.
- **Pass (sample)** – passed on fictional sample responses.
- **Pass (double)** – passed with stand-in modules through the real adapters.
- **Pending** – needs the real module, real reports or real Streamlit.

No "Pass" here says that a real module or real report works.

## Upload

| ID | Test | Result | Automated test |
|---|---|---|---|
| U01 | Three valid PDFs | Pass (double) | test_U01_three_valid_pdfs_are_accepted_and_processed |
| U02 | One PDF | Pass | test_U02_one_pdf_does_not_start_processing |
| U03 | Two PDFs | Pass | test_U03_two_pdfs_do_not_start_processing |
| U04 | More than three | Pass (double) | test_U04_more_than_three_pdfs_are_all_processed |
| U05 | Non-PDF, renamed file | Pass | test_U05_non_pdf_is_rejected, test_U05_renamed_non_pdf_is_rejected |
| U06 | Duplicates | Pass | test_U06_duplicate_content_under_other_name_is_detected, test_U06_same_name_with_different_content_is_rejected |
| U07 | Empty | Pass | test_U07_empty_file_is_rejected |
| U08 | Corrupt, truncated | Pass | test_U08_corrupt_pdf_is_rejected, test_U08_truncated_pdf_does_not_crash |
| U09 | Scanned, password-protected | Pass | test_U09_scanned_pdf_is_rejected_with_advice, test_U09_password_protected_pdf_is_rejected |
| U10 | Re-upload | Pass (double) | test_U10_reprocessing_same_reports_does_not_repeat_work, test_U10_replacing_a_report_invalidates_index_and_answers |

## Dashboard

| ID | Test | Result | Automated test |
|---|---|---|---|
| D01 | All values | Pass (sample) | test_D01_all_revenue_values_render_three_bars |
| D02 | Missing value | Pass (sample) | test_D02_missing_value_is_unavailable_not_zero |
| D03 | Different units | Pass (sample) | test_D03_different_units_warn_and_use_separate_axes |
| D04 | Different years | Pass (sample) | test_D04_different_years_are_displayed |
| D05 | Missing citation | Pass (sample) | test_D05_missing_citation_is_flagged_and_hatched |
| D06 | Empty data | Pass (sample) | test_D06_empty_data |
| D07 | Invalid value | Pass (sample) | test_D07_invalid_values_do_not_crash_or_plot |
| D08 | Chart and source table | Pass (sample) | test_D08_all_values_have_chart_and_source_table |

## Question answering

Q01–Q05, Q11 and Q12 use a fixed mock lookup. They test **display only**, not
retrieval or refusal quality.

| ID | Test | Result | Automated test |
|---|---|---|---|
| Q01–Q03 | Answerable | Pass (sample) | test_Q01_to_Q03_answerable_sample_questions |
| Q04, Q05, Q11, Q12 | Unanswerable, ambiguous | Pass (sample); Pending Member 2 | test_Q04_Q05_Q11_Q12_unanswerable_is_not_found |
| Q06 | Unuploaded company | Pass (citation check only) | test_Q06_citation_for_unuploaded_company_is_withheld |
| Q07 | Empty question | Pass | test_Q07_invalid_question_gets_validation_message |
| Q08 | No or invalid citation | Pass | test_Q08_answer_without_citation_is_withheld, test_Q08_invalid_citation_is_withheld |
| Q09 | Multiple citations | Pass | test_Q09_multiple_citations_are_all_kept |
| Q10 | Backend error | Pass | test_Q10_backend_error_is_not_reported_as_not_found, test_Q10_failure_disguised_as_not_found_is_an_error |

## Integration

| ID | Test | Result | Automated test |
|---|---|---|---|
| I01 | Member 1 connected | Pass (double); **Pending** | test_I01_member1_output_is_displayed_metadata |
| I02 | Member 2 connected | Pass (double); **Pending** | test_I02_member2_answer_and_citation |
| I03 | Member 3 connected | Pass (double); **Pending** | test_I03_member3_comparison |
| I04 | Member 1 unavailable | Pass | test_I04_member1_unavailable |
| I05 | Member 2 unavailable | Pass | test_I05_member2_unavailable |
| I06 | Member 3 unavailable | Pass | test_I06_member3_unavailable |
| I07 | Malformed responses, import errors | Pass | test_I07_malformed_extraction_marks_report_failed and other test_I07_* |
| I08 | Mock and real separation | Pass | test_I08_live_mode_rejects_sample_tagged_payloads, test_I08_live_mode_never_falls_back_to_sample_data |
| I09 | End to end | Pass (double); **Pending** | test_I09_end_to_end_with_test_doubles |

## Interface

`tests/test_ui_smoke.py` runs the view code against a **stub**, not Streamlit.

## Manual checks still to do (record results)

| Check | Result |
|---|---|
| `python -m pytest` with Streamlit installed (real-app tests run) | |
| `streamlit run app.py` starts; all six tabs display | |
| Selected tab behaves well after each button press | |
| Upload, remove and re-upload files | |
| Switch Live → Sample → Live; uploads and results stay separate | |
| Browser refresh | |
| Real annual reports: size, time taken, scanned-page warnings | |
| Cited PDF pages match chart values and answers | |
