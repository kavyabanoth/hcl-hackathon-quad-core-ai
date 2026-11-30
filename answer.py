import json, re, requests
from retrieve import search_all
from citation_validator import validate

NOT_FOUND = {"answer": "Not found in the reports", "citations": [], "found": False}
THRESHOLD = 0.5            # calibrate again on the real chunks
MODEL = "llama3.1:8b"

SYSTEM = """You answer questions using ONLY the numbered excerpts from annual reports.
Rules:
- No outside knowledge, no predictions, no investment advice.
- If the excerpts do not clearly contain the answer, set "found" to false.
- Cite the excerpt numbers you used.
- Do not mention page numbers in the answer text.
Reply with JSON only: {"found": true or false, "answer": "...", "sources": [1, 2]}"""

OTHER_COMPANIES = ["wipro", "tech mahindra", "ltimindtree", "mphasis",
                   "cognizant", "accenture"]
PREDICTIVE = [r"(share|stock)\s+price.*(will|next|forecast|target|predict)",
              r"should\s+i\s+(buy|sell|invest|hold)",
              r"investment\s+advice", r"price\s+target"]

def out_of_scope(q):
    ql = q.lower()
    if any(re.search(p, ql) for p in PREDICTIVE):
        return True
    return any(re.search(rf"\b{re.escape(n)}\b", ql) for n in OTHER_COMPANIES)

def call_llm(system, user):
    r = requests.post("http://localhost:11434/api/chat", json={
        "model": MODEL, "stream": False, "format": "json",
        "options": {"temperature": 0},
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}]}, timeout=180)
    return r.json()["message"]["content"]

def answer(question):
    if out_of_scope(question):                        # layer 0: scope rule
        return NOT_FOUND
    hits = search_all(question)
    if not hits or hits[0][0] < THRESHOLD:            # layer 1: retrieval score
        return NOT_FOUND
    ctx = "\n\n".join(f"[{i}] ({c['company']}, page {c['pdf_page']})\n{c['text']}"
                      for i, (_, c) in enumerate(hits, 1))
    try:
        out = json.loads(call_llm(SYSTEM, f"Excerpts:\n{ctx}\n\nQuestion: {question}"))
    except Exception:
        return NOT_FOUND
    if not out.get("found"):                          # layer 2: LLM says not found
        return NOT_FOUND
    cites, reason = validate(question, out, hits)     # layers 3-4: citation validator
    if cites is None:
        return NOT_FOUND
    return {"answer": out["answer"], "citations": cites, "found": True}