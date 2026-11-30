import json
import requests

from retrieve import search_all, index_warnings
from citation_validator import validate


MODEL = "llama3.1:8b"
OLLAMA_URL = "http://localhost:11434/api/chat"
THRESHOLD = 0.5

NOT_FOUND = {
    "status": "not_found",
    "answer": "Not found in the reports.",
    "citations": [],
    "evidence": [],
    "warnings": []
}


def out_of_scope(question):
    q = question.lower()

    unsupported_companies = [
        "wipro",
        "tech mahindra",
        "ltimindtree",
        "mphasis",
        "cognizant",
        "accenture"
    ]

    if any(company in q for company in unsupported_companies):
        return True

    prediction_terms = [
        "future share price",
        "stock price prediction",
        "predict share price",
        "next year's stock price"
    ]

    return any(term in q for term in prediction_terms)


def call_llm(context, question):
    system_prompt = """
You are a financial report question-answering assistant.

Rules:
1. Answer only using the provided report excerpts.
2. Do not use outside knowledge.
3. Do not invent facts, figures, or citations.
4. If the excerpts do not contain sufficient evidence,
   return found as false.
5. Cite the excerpt numbers supporting your answer.
6. Return valid JSON only.

Required format:
{
    "found": true,
    "answer": "Your answer",
    "sources": [1, 2]
}
"""

    response = requests.post(
        OLLAMA_URL,
        json={
            "model": MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": (
                        f"Question: {question}\n\n"
                        f"Report excerpts:\n{context}"
                    )
                }
            ],
            "stream": False,
            "format": "json"
        },
        timeout=180
    )

    response.raise_for_status()

    content = response.json()["message"]["content"]
    return json.loads(content)


def answer(question):
    if out_of_scope(question):
        return NOT_FOUND.copy()

    hits = search_all(question)

    if not hits:
        return NOT_FOUND.copy()

    # Reject weak retrieval results.
    if hits[0][0] < THRESHOLD:
        return {
            **NOT_FOUND,
            "status": "insufficient_evidence"
        }

    # Build context with traceable source information.
    context = "\n\n".join(
        (
            f"[{i}] "
            f"Company: {chunk['company']}, "
            f"Report: {chunk['report']}, "
            f"Year: {chunk['year']}, "
            f"Page: {chunk['page']}, "
            f"Section: {chunk['section']}, "
            f"Basis: {chunk['statement_basis']}\n"
            f"{chunk['text']}"
        )
        for i, (_, chunk) in enumerate(hits, 1)
    )

    try:
        output = call_llm(context, question)

        if not isinstance(output, dict):
            raise ValueError("LLM returned an invalid response")

        if output.get("found") is not True:
            return {
                **NOT_FOUND,
                "status": "insufficient_evidence"
            }

        citations, error = validate(question, output, hits)

        if error:
            return {
                "status": "insufficient_evidence",
                "answer": "The answer could not be verified against the report citations.",
                "citations": [],
                "evidence": [],
                "warnings": [error]
            }

        # Include only the excerpts actually cited by the LLM.
        cited_numbers = list(dict.fromkeys(output["sources"]))

        evidence = []
        for number in cited_numbers:
            chunk = hits[number - 1][1]

            evidence.append({
                "text": chunk["text"],
                "company": chunk["company"],
                "report": chunk["report"],
                "page": chunk["page"],
                "section": chunk["section"],
                "statement_basis": chunk["statement_basis"]
            })

        warnings = list(index_warnings)

        return {
            "status": "answered",
            "answer": str(output.get("answer", "")),
            "citations": citations,
            "evidence": evidence,
            "warnings": warnings
        }

    except Exception as error:
        return {
            "status": "error",
            "answer": "",
            "citations": [],
            "evidence": [],
            "warnings": [str(error)]
        }


if __name__ == "__main__":
    questions = [
        "What was Infosys attrition?",
        "What was TCS operating margin?",
        "How many times did the Infosys board meet?",
        "What will TCS share price be next year?",
        "Who is the CEO of Wipro?"
    ]

    for question in questions:
        print(question, "->", answer(question), "\n")