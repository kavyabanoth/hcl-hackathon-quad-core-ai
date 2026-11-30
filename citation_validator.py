import re
from retrieve import companies_in

def numbers_ok(answer_text, cited_chunks):
    """Every figure in the answer must appear in the cited text."""
    nums = re.findall(r"\d+(?:\.\d+)?", answer_text.replace(",", ""))
    ctx = " ".join(c["text"] for c in cited_chunks).replace(",", "")
    return all(re.search(rf"(?<![\d.]){re.escape(n)}(?!\d)", ctx) for n in nums)

def validate(question, out, hits):
    """Returns (citations, None) if valid, or (None, reason) if the answer must be refused."""
    src = out.get("sources")
    if not isinstance(src, list) or not src:
        return None, "no sources given"
    if not all(isinstance(n, int) and 1 <= n <= len(hits) for n in src):
        return None, "source number does not match a retrieved excerpt"

    cited = [hits[n - 1][1] for n in dict.fromkeys(src)]

    named = companies_in(question)
    if len(named) == 1 and any(c["company"] != named[0] for c in cited):
        return None, "cited a company the question did not ask about"

    if not numbers_ok(str(out.get("answer", "")), cited):
        return None, "answer contains a figure not found in the cited text"

    cites, seen = [], set()
    for c in cited:
        key = (c["company"], c["pdf_page"])
        if key not in seen:
            seen.add(key)
            cites.append({"company": c["company"], "page": c["pdf_page"]})
    return cites, None
