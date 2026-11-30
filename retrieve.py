import json, os, re
from rank_bm25 import BM25Okapi

PATH = os.environ.get("CHUNKS_PATH", "data/chunks.jsonl")
chunks = [json.loads(l) for l in open(PATH, encoding="utf-8")]
tok = lambda s: re.findall(r"\w+", s.lower())
bm = BM25Okapi([tok(c["text"]) for c in chunks])

ALIASES = {"HCLTech": ["hcl", "hcltech"],
           "TCS": ["tcs", "tata consultancy"],
           "Infosys": ["infosys", "infy"]}

def companies_in(q):
    ql = q.lower()
    return [c for c, names in ALIASES.items() if any(n in ql for n in names)]

def search_all(q, k=4):
    """Returns [(score, chunk)] best-first."""
    scores = bm.get_scores(tok(q))
    named = companies_in(q)
    targets = named if len(named) == 1 else ["HCLTech", "TCS", "Infosys"]
    out = []
    for comp in targets:
        idx = [i for i, c in enumerate(chunks) if c["company"] == comp]
        idx.sort(key=lambda i: -scores[i])
        per = k if len(targets) == 1 else max(2, k // 2)
        out += [(scores[i], chunks[i]) for i in idx[:per]]
    return sorted(out, key=lambda x: -x[0])

if __name__ == "__main__":
    import sys
    q = " ".join(sys.argv[1:]) or "Infosys attrition rate"
    for s, c in search_all(q, k=3):
        print(round(s, 2), c["company"], "p.", c["pdf_page"], "|", c["text"][:80])