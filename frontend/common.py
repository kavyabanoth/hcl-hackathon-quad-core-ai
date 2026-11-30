"""Small helpers shared by the validators."""
from __future__ import annotations

import numbers
import re
from typing import Any

NOT_FOUND_MESSAGE = "Not found in the reports."
MIN_REPORTS = 3
MAX_PAGE = 100_000


class ContractError(ValueError):
    """A backend returned data that does not match the agreed contract."""


def clean_str(value: Any) -> str | None:
    """Return a stripped non-empty string, otherwise None."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value or None


def short(value: Any, limit: int = 40) -> str:
    """Printable form of an untrusted value that can never raise."""
    try:
        return repr(value)[:limit]
    except Exception:
        return f"<unprintable {type(value).__name__}>"


def squash(text: str) -> str:
    """Case-fold and collapse whitespace, for tolerant text comparison."""
    return " ".join(text.split()).casefold()


_LEGAL_SUFFIXES = {"limited", "ltd", "pvt", "private"}


def name_key(name: Any) -> str:
    """Comparison key for company names ('ABC Ltd.' == 'abc limited')."""
    text = clean_str(name)
    if text is None:
        return ""
    words = re.sub(r"[^\w\s]", " ", text.casefold()).split()
    while len(words) > 1 and words[-1] in _LEGAL_SUFFIXES:
        words.pop()
    return " ".join(words)


def parse_page(value: Any, page_count: int | None = None) -> int | None:
    """Return a valid 1-based page number, otherwise None.

    Accepts ints, integral floats and digit strings. Booleans are rejected.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        value = value.strip()
        if not re.fullmatch(r"[0-9]{1,6}", value):
            return None
        value = int(value)
    if isinstance(value, numbers.Real) and not isinstance(value, numbers.Integral):
        if not float(value).is_integer():
            return None
        value = int(value)
    # numbers.Integral also covers NumPy integers coming from pandas.
    if not isinstance(value, numbers.Integral):
        return None
    value = int(value)
    if value < 1 or value > MAX_PAGE or (page_count is not None and value > page_count):
        return None
    return value


def normalise_year(value: Any) -> str | None:
    """Map 'FY2024-25', 'FY 2024-2025' and 'FY25' to '2024-25'.

    Unrecognised formats are returned unchanged so that they show up as a
    mismatch instead of being silently treated as equal.
    """
    text = clean_str(value)
    if text is None:
        return None
    compact = re.sub(r"\s+", "", text.replace("–", "-").replace("—", "-"))
    match = re.fullmatch(r"(?i)(?:FY)?(20\d{2})-(?:20)?(\d{2})", compact)
    if match:
        return f"{match.group(1)}-{match.group(2)}"
    match = re.fullmatch(r"(?i)FY(?:20)?(\d{2})", compact)
    if match:
        end = int(match.group(1))
        return f"{2000 + end - 1}-{end:02d}"
    return text
