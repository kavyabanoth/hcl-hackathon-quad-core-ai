# Integration guide

All contracts here are **proposals**. Agree them with each member before the demo.

## Steps for each module

1. Read the member's actual code: function name, arguments, return value.
2. Copy their package into the project root (or install it). Add its dependencies
   to `requirements.txt`.
3. Set `module` and `function` in `integration/config.py`.
4. If their shapes differ, adapt only that member's file: `integration/member1.py`,
   `member2.py` or `member3.py` (`prepare_args`, `*_to_contract`).
5. Run `python -m pytest`, then test in Live mode with the real reports.
6. Update the status tables in `README.md`, `REPORT.md` and `TEST_PLAN.md`.

"Function found" on the Overview tab means only that the import worked.

Backend functions run in a worker thread with a timeout, so they must not call
Streamlit. Raise an exception on failure; do not return "not found" for an error.

## Member 1 – extraction

`function(file_name: str, pdf_bytes: bytes) -> list[dict]` (a single dict also works)

| Field | Required | Notes |
|---|---|---|
| page | yes | 1-based **PDF page index**, not the printed page number |
| text | yes | non-empty |
| company | **needed for grounding** | if absent, citations and chart values for that report are withheld |
| financial_year | expected | e.g. `2024-25` |
| report | expected | defaults to the file name; citations may use either |
| section, reporting_period | optional | |

The adapter adds `file_name` to every record before passing records on.
A page-numbering mismatch (printed vs PDF index) is the likeliest source of wrong
citations: agree it across all members.

## Member 2 – retrieval and question answering

`index(records) -> {"status": "indexed", "indexed_reports": [file_name, ...]}`
Optional. It must replace any earlier index. Without it, the app shows readiness
as "Not reported".

`answer(question: str) -> dict`

```python
{"status": "answered",            # or "not_found", "insufficient_evidence", "error"
 "answer": "...",
 "citations": [{"company": "...", "report": "...", "page": 45, "section": "..."}],
 "evidence": [{"text": "...", "company": "...", "report": "...", "page": 45}],
 "warnings": []}                   # optional, e.g. conflicting evidence
```

- `company` and `report` must match values from Member 1 (`report` or `file_name`).
- A citation needs a page, or a section if there is no page.
- For `not_found`, send an empty answer or exactly "Not found in the reports." and no `error`;
  anything else is shown as a processing error.
- Plain strings are accepted as evidence, but dicts keep each passage tied to its source.
- Member 2 decides refusals: external news, price predictions, investment advice,
  companies not uploaded, ambiguous or unsupported questions.

If Member 2's code needs the index object kept between calls, keep it inside
their module.

## Member 3 – comparison

`function(metric_key: str, records: list[dict]) -> dict`
`metric_key`: `revenue`, `operating_margin`, `headcount`, `attrition`.

```python
{"metric": "Revenue",             # an accepted name: see METRICS in frontend/comparison.py
 "unit": "<unit>",
 "financial_year": "2024-25",
 "data": [{"company": "...", "value": 123.0, "page": 45, "report": "...",
           # optional per item: unit, financial_year, basis, definition,
           # reporting_period, section, restated, note
          }]}
```

- `value` is a number, or `None` when unavailable. Never send 0 for missing, or text.
- `page` is required for a traceable chart.
- Send `basis` (consolidated or standalone) so that mismatches are visible.


## Current integration wiring

- **Member 1 / PDF ingestion:** `integration.member1.extract()` calls
  `data_ingestion1.document_processor.DocumentProcessor` on uploaded PDF bytes.
  It returns one frontend record per PDF page, preserving company, financial year,
  report name, page, section, statement basis, text and extracted tables.
  It also calls `data_ingestion1.chunking.chunk_documents()` and attaches
  page-bound chunk dictionaries to each page record for downstream RAG indexing.
- **PDF extractor:** `data_ingestion1.pdf_extractor` contains the PyMuPDF and
  pdfplumber extraction implementation. `pdf_extraction.py` is retained as a
  package-compatible alias.
- **Member 3 / metrics:** `integration.member3.compare()` adapts extracted page
  records to `metrics.pipeline.run_module3_pipeline()` and maps the Module 3
  comparison result to the dashboard contract. Supported dashboard metrics are
  revenue, operating margin and employee headcount. Attrition is not implemented
  in the supplied metrics package.
- **Reporting basis:** the adapter never combines consolidated and standalone
  results. If more than one basis exists, it selects the basis with the greatest
  coverage (then consolidated as tie-breaker) and emits a warning.
- **Member 2 / RAG Q&A:** remains unconnected because the retrieval/answering
  implementation is not included in this ZIP. Live Q&A indexing/readiness will
  therefore remain unavailable until that module is supplied and configured.
