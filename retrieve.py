import json
import os
import re
from rank_bm25 import BM25Okapi


# ---------------- CONFIGURATION ----------------

ALIASES = {
    "HCLTech": ["hcl", "hcltech"],
    "Tata Consultancy Services": [
        "tcs",
        "tata consultancy",
        "tata consultancy services"
    ],
    "Infosys": ["infosys", "infy"]
}

chunks = []
bm = None
index_warnings = []


# ---------------- TEXT PROCESSING ----------------

def tok(text):
    return re.findall(r"\w+", str(text).lower())


def normalize_company(company):
    value = str(company or "").strip().lower()

    for canonical, aliases in ALIASES.items():
        if value == canonical.lower():
            return canonical

        if value in aliases:
            return canonical

    return str(company or "Unknown").strip()


def companies_in(question):
    q = str(question).lower()
    found = []

    for company, aliases in ALIASES.items():
        names = [company.lower()] + aliases

        if any(
            re.search(rf"\b{re.escape(name)}\b", q)
            for name in names
        ):
            found.append(company)

    return found


# ---------------- RECORD NORMALIZATION ----------------

def normalize_record(record):
    text = str(record.get("text") or "").strip()

    if not text:
        return None

    return {
        "company": normalize_company(record.get("company")),
        "year": record.get("year") or record.get("fy")
                or record.get("financial_year"),
        "report": record.get("report_name")
                  or record.get("report")
                  or record.get("file_name")
                  or record.get("source_file")
                  or "Unknown report",
        "page": record.get("page_number")
                or record.get("pdf_page")
                or record.get("page"),
        "section": record.get("section"),
        "statement_basis": str(
            record.get("statement_basis") or "unknown"
        ).strip().lower(),
        "text": text
    }


# ---------------- INDEXING ----------------

def index(records):
    global chunks, bm, index_warnings

    if not isinstance(records, list):
        raise TypeError("records must be a list of dictionaries")

    normalized = []

    for record in records:
        if not isinstance(record, dict):
            continue

        item = normalize_record(record)

        if item:
            normalized.append(item)

    if not normalized:
        raise ValueError("No valid records available for indexing")

    # Replace the previous index completely.
    chunks = normalized

    bm = BM25Okapi([
        tok(chunk["text"]) for chunk in chunks
    ])

    index_warnings = []

    if any(c["statement_basis"] == "unknown" for c in chunks):
        index_warnings.append(
            "Some records have unknown reporting basis."
        )

    reports = sorted(set(c["report"] for c in chunks))

    return {
        "status": "indexed",
        "indexed_reports": reports,
        "record_count": len(chunks),
        "warnings": index_warnings
    }


# ---------------- OPTIONAL LOCAL SAMPLE LOADING ----------------

def load_sample_data():
    path = os.environ.get("CHUNKS_PATH")

    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as file:
            records = [json.loads(line) for line in file if line.strip()]

        index(records)


load_sample_data()


# ---------------- REPORTING BASIS SELECTION ----------------

def select_basis(records):
    """
    Prefer consolidated records.
    Fall back to standalone when consolidated is unavailable.
    Use unknown only when neither known basis is available.
    """

    consolidated = [
        c for c in records
        if c["statement_basis"] == "consolidated"
    ]

    standalone = [
        c for c in records
        if c["statement_basis"] == "standalone"
    ]

    if consolidated:
        return consolidated

    if standalone:
        return standalone

    return [
        c for c in records
        if c["statement_basis"] == "unknown"
    ]


# ---------------- BM25 RETRIEVAL ----------------

def search_all(question, k=4):
    """Return [(score, record)] in best-first order."""

    if bm is None or not chunks:
        return []

    scores = bm.get_scores(tok(question))

    named = companies_in(question)

    targets = named if named else list(ALIASES.keys())

    out = []

    for company in targets:

        company_records = [
            (i, c)
            for i, c in enumerate(chunks)
            if c["company"] == company
        ]

        if not company_records:
            continue

        # Choose one reporting basis for this company.
        selected = select_basis([
            record for _, record in company_records
        ])

        selected_ids = {
            id(record) for record in selected
        }

        company_records = [
            (i, c)
            for i, c in company_records
            if id(c) in selected_ids
        ]

        company_records.sort(
            key=lambda item: -scores[item[0]]
        )

        per_company = k if len(targets) == 1 else max(2, k // len(targets))

        out.extend([
            (scores[i], record)
            for i, record in company_records[:per_company]
        ])

    return sorted(out, key=lambda item: -item[0])


# ---------------- COMMAND LINE TEST ----------------

if __name__ == "__main__":
    import sys

    question = " ".join(sys.argv[1:]) or "Infosys attrition rate"

    for score, record in search_all(question, k=3):
        print(
            round(score, 2),
            record["company"],
            "p.", record["page"],
            "|", record["text"][:100]
        )