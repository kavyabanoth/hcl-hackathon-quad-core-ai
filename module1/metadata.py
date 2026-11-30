"""Metadata extraction and normalization utilities for annual-report PDFs."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable, Optional

# Known NSE-listed Indian IT services / technology companies and common aliases.
COMPANY_ALIASES: dict[str, tuple[str, ...]] = {
    "Tata Consultancy Services": (
        "tata consultancy services limited",
        "tata consultancy services ltd",
        "tata consultancy services",
        "tcs limited",
        "tcs",
    ),
    "Infosys": (
        "infosys limited",
        "infosys ltd",
        "infosys",
    ),
    "HCLTech": (
        "hcl technologies limited",
        "hcl technologies ltd",
        "hcl technologies",
        "hcltech",
        "hcl tech",
    ),
    "Wipro": (
        "wipro limited",
        "wipro ltd",
        "wipro",
    ),
    "Tech Mahindra": (
        "tech mahindra limited",
        "tech mahindra ltd",
        "tech mahindra",
    ),
    "LTIMindtree": (
        "ltimindtree limited",
        "ltimindtree ltd",
        "ltimindtree",
        "lti mindtree",
    ),
    "Persistent Systems": (
        "persistent systems limited",
        "persistent systems ltd",
        "persistent systems",
    ),
    "Coforge": (
        "coforge limited",
        "coforge ltd",
        "coforge",
    ),
    "Mphasis": (
        "mphasis limited",
        "mphasis ltd",
        "mphasis",
    ),
    "KPIT Technologies": (
        "kpit technologies limited",
        "kpit technologies ltd",
        "kpit technologies",
    ),
    "Tata Elxsi": (
        "tata elxsi limited",
        "tata elxsi ltd",
        "tata elxsi",
    ),
    "Cyient": (
        "cyient limited",
        "cyient ltd",
        "cyient",
    ),
    "Birlasoft": (
        "birlasoft limited",
        "birlasoft ltd",
        "birlasoft",
    ),
    "Zensar Technologies": (
        "zensar technologies limited",
        "zensar technologies ltd",
        "zensar technologies",
    ),
    "Sonata Software": (
        "sonata software limited",
        "sonata software ltd",
        "sonata software",
    ),
    "Happiest Minds": (
        "happiest minds technologies limited",
        "happiest minds technologies",
        "happiest minds",
    ),
}

SECTION_PATTERNS: list[tuple[str, tuple[str, ...]]] = [
    ("Consolidated Financial Statements", (
        r"\bconsolidated\s+financial\s+statements\b",
        r"\bconsolidated\s+statement\s+of\s+profit\s+and\s+loss\b",
        r"\bconsolidated\s+balance\s+sheet\b",
        r"\bconsolidated\s+cash\s+flow\b",
    )),
    ("Standalone Financial Statements", (
        r"\bstandalone\s+financial\s+statements\b",
        r"\bstandalone\s+statement\s+of\s+profit\s+and\s+loss\b",
        r"\bstandalone\s+balance\s+sheet\b",
        r"\bstandalone\s+cash\s+flow\b",
    )),
    ("Independent Auditor's Report", (
        r"\bindependent\s+auditor['’]?s\s+report\b",
        r"\bauditors['’]?\s+report\b",
    )),
    ("Notes to Financial Statements", (
        r"\bnotes\s+to\s+(?:the\s+)?(?:consolidated|standalone)?\s*financial\s+statements\b",
        r"\bsignificant\s+accounting\s+policies\b",
    )),
    ("Management Discussion and Analysis", (
        r"\bmanagement\s+discussion\s+and\s+analysis\b",
        r"\bmd&a\b",
    )),
    ("Business Responsibility and Sustainability Report", (
        r"\bbusiness\s+responsibility\s+and\s+sustainability\s+report\b",
        r"\bbrsr\b",
    )),
    ("Corporate Governance", (
        r"\breport\s+on\s+corporate\s+governance\b",
        r"\bcorporate\s+governance\s+report\b",
    )),
    ("Board's Report", (
        r"\bboard['’]?s\s+report\b",
        r"\bdirectors['’]?\s+report\b",
    )),
    ("Corporate Overview", (
        r"\bcorporate\s+overview\b",
        r"\bfinancial\s+highlights\b",
        r"\bkey\s+highlights\b",
        r"\bchairperson['’]?s\s+letter\b",
        r"\bceo['’]?s\s+letter\b",
        r"\bmanaging\s+director\b",
    )),
    ("Shareholder Information", (
        r"\bnotice\s+of\s+(?:the\s+)?annual\s+general\s+meeting\b",
        r"\bshareholder\s+information\b",
    )),
]


@dataclass
class DocumentMetadata:
    """Metadata identified for an annual-report PDF."""

    file_name: str
    file_path: str
    report_name: str
    company: str
    financial_year: str
    fiscal_year_end: Optional[int]
    raw_year_mentions: list[str] = field(default_factory=list)
    total_pages: int = 0
    readable_pages: int = 0
    total_tables: int = 0
    is_consolidated_present: bool = False
    is_standalone_present: bool = False
    sections_detected: list[str] = field(default_factory=list)
    status: str = "ok"
    error_message: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)


def normalize_financial_year_label(raw_year: str) -> tuple[str, Optional[int]]:
    """Normalize diverse FY strings into canonical 'FY2024-25' and fiscal end year."""
    cleaned = raw_year.strip()

    # Pattern 1: 2024-25 or 2024-2025 or FY2024-25 or FY 2024-2025
    span_match = re.search(r"(?:FY\s*)?(20\d{2})\s*[-/–]\s*(\d{2,4})", cleaned, re.IGNORECASE)
    if span_match:
        start_yr = int(span_match.group(1))
        end_part = span_match.group(2)
        end_yr = int(end_part) if len(end_part) == 4 else (start_yr // 100) * 100 + int(end_part)
        if end_yr < start_yr:
            end_yr += 100
        return f"FY{start_yr}-{str(end_yr)[-2:]}", end_yr

    # Pattern 2: FY25 or FY 2025 or FY2025
    fy_match = re.search(r"\bFY\s*['’]?\s*(\d{2,4})\b", cleaned, re.IGNORECASE)
    if fy_match:
        yr_str = fy_match.group(1)
        end_yr = int(yr_str) if len(yr_str) == 4 else 2000 + int(yr_str)
        start_yr = end_yr - 1
        return f"FY{start_yr}-{str(end_yr)[-2:]}", end_yr

    # Pattern 3: Year ended March 31, 2025
    march_match = re.search(
        r"(?:year\s+ended|ended\s+on|as\s+at)\s+(?:March\s+31|31\s+March|31\.03\.?)\s*,?\s*(20\d{2})",
        cleaned,
        re.IGNORECASE,
    )
    if march_match:
        end_yr = int(march_match.group(1))
        return f"FY{end_yr - 1}-{str(end_yr)[-2:]}", end_yr

    # Pattern 4: Standalone 4-digit year 20xx
    single_match = re.search(r"\b(20[1-3]\d)\b", cleaned)
    if single_match:
        end_yr = int(single_match.group(1))
        return f"FY{end_yr - 1}-{str(end_yr)[-2:]}", end_yr

    return "Unknown FY", None


def identify_company_name(pages_text: Iterable[str], file_name: str = "") -> str:
    """Identify the company name from front-matter pages with filename fallback."""
    front_pages = list(pages_text)[:8]
    combined = "\n".join(front_pages).lower()

    # Score known companies by frequency and early occurrence.
    best_company: Optional[str] = None
    best_score = 0
    for canonical, aliases in COMPANY_ALIASES.items():
        score = 0
        for idx, page in enumerate(front_pages):
            page_low = page.lower()
            weight = max(1, 5 - idx)
            for alias in aliases:
                matches = len(re.findall(rf"\b{re.escape(alias)}\b", page_low))
                if matches:
                    # Exact "Limited" / "Ltd" suffix gets higher confidence.
                    suffix_bonus = 2 if ("limited" in alias or "ltd" in alias) else 1
                    score += matches * weight * suffix_bonus
        if score > best_score:
            best_score = score
            best_company = canonical

    if best_company and best_score > 0:
        return best_company

    # Heuristic fallback: look for "<Name> Limited" or "<Name> Ltd" in the first 3 pages.
    first_text = "\n".join(front_pages[:3])
    limited_matches = re.findall(
        r"\b([A-Z][A-Za-z0-9&\s]{2,45}?\s+(?:Limited|Ltd\.?))\b",
        first_text,
    )
    for candidate in limited_matches:
        cleaned = re.sub(r"\s+", " ", candidate).strip(" .,-")
        low = cleaned.lower()
        if any(skip in low for skip in ("private limited", "national stock exchange", "securities")):
            continue
        if len(cleaned) >= 5:
            return cleaned

    # Final fallback: filename stem
    stem = Path(file_name).stem if file_name else ""
    for canonical, aliases in COMPANY_ALIASES.items():
        stem_low = stem.lower().replace("_", " ").replace("-", " ")
        if any(alias in stem_low for alias in aliases):
            return canonical

    cleaned_stem = re.sub(r"[_\-]+", " ", stem).strip()
    cleaned_stem = re.sub(r"\b(annual|report|integrated|fy\d{2,4}|20\d{2})\b", "", cleaned_stem, flags=re.IGNORECASE)
    cleaned_stem = re.sub(r"\s+", " ", cleaned_stem).strip()
    return cleaned_stem.title() if cleaned_stem else "Unknown Company"


def identify_financial_year(pages_text: Iterable[str], file_name: str = "") -> tuple[str, Optional[int], list[str]]:
    """Identify the primary financial year covered by an annual report."""
    front_pages = list(pages_text)[:10]
    counts: dict[str, int] = {}
    end_years: dict[str, int] = {}
    raw_mentions: list[str] = []

    patterns = [
        r"(?:FY\s*)?20\d{2}\s*[-/–]\s*\d{2,4}",
        r"\bFY\s*['’]?\s*\d{2,4}\b",
        r"(?:year\s+ended|ended\s+on)\s+(?:March\s+31|31\s+March)\s*,?\s*20\d{2}",
    ]

    for idx, page in enumerate(front_pages):
        weight = max(1, 6 - idx)
        for pattern in patterns:
            for m in re.finditer(pattern, page, re.IGNORECASE):
                raw = re.sub(r"\s+", " ", m.group(0)).strip()
                if raw not in raw_mentions:
                    raw_mentions.append(raw)
                norm, end_yr = normalize_financial_year_label(raw)
                if norm != "Unknown FY" and end_yr is not None:
                    counts[norm] = counts.get(norm, 0) + weight
                    end_years[norm] = end_yr

    # Check filename if front matter was inconclusive or as a tiebreaker.
    if file_name:
        norm_fn, end_fn = normalize_financial_year_label(file_name)
        if norm_fn != "Unknown FY" and end_fn is not None:
            counts[norm_fn] = counts.get(norm_fn, 0) + 5
            end_years[norm_fn] = end_fn
            if file_name not in raw_mentions:
                raw_mentions.append(Path(file_name).stem)

    if not counts:
        return "Unknown FY", None, raw_mentions

    # Prefer the highest-scoring FY; on near-ties, prefer the latest fiscal year (annual reports mention prior year for comparison).
    max_score = max(counts.values())
    top_candidates = [fy for fy, sc in counts.items() if sc >= max_score * 0.7]
    chosen = max(top_candidates, key=lambda fy: (end_years[fy], counts[fy]))
    return chosen, end_years[chosen], raw_mentions[:10]


def detect_section_heading(page_text: str, prev_section: str = "Front Matter", page_number: int = 1) -> str:
    """Detect the primary annual-report section for a page."""
    if page_number <= 2 and not any(
        re.search(pat, page_text, re.IGNORECASE)
        for _, pats in SECTION_PATTERNS
        for pat in pats
    ):
        return "Cover & Title Page"

    head_snippet = page_text[:1500]
    for section_name, patterns in SECTION_PATTERNS:
        for pat in patterns:
            if re.search(pat, head_snippet, re.IGNORECASE):
                return section_name

    # Check full page if head snippet didn't match a major transition.
    for section_name, patterns in SECTION_PATTERNS:
        for pat in patterns:
            if re.search(pat, page_text, re.IGNORECASE):
                return section_name

    return prev_section or "General"


def detect_statement_basis(text: str) -> str:
    """Classify text snippet or page as 'consolidated', 'standalone', or 'unknown'."""
    low = text.lower()
    has_cons = "consolidated" in low
    has_stand = "standalone" in low
    if has_cons and not has_stand:
        return "consolidated"
    if has_stand and not has_cons:
        return "standalone"
    if has_cons and has_stand:
        # Decide by whichever appears earlier in the heading/top 400 chars.
        c_idx = low.find("consolidated")
        s_idx = low.find("standalone")
        return "consolidated" if c_idx <= s_idx else "standalone"
    return "unknown"
