"""Adapter for Member 2 (retrieval and question answering).

Proposed contract (NOT yet confirmed):
    index(records: list[dict]) -> {"status": "indexed", "indexed_reports": [file_name, ...]}
        Optional. Must REPLACE any earlier index.
    answer(question: str) -> {"status": "answered" | "not_found" | "insufficient_evidence" | "error",
                              "answer": str, "citations": [...], "evidence": [...]}
    citation: {"company", "report", "page", "section" (optional)}
    evidence item: str, or {"text", "company", "report", "page", "section"}
"""
from . import config
from .base import Result, guarded_call


def index_to_contract(raw):
    return raw


def answer_to_contract(raw):
    return raw


def index(records: list[dict]) -> Result:
    return guarded_call(config.MEMBER2_INDEX, index_to_contract, records)


def answer(question: str) -> Result:
    return guarded_call(config.MEMBER2_ANSWER, answer_to_contract, question)
