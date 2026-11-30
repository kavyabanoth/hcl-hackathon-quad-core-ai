"""Lightweight checks on uploaded files.

This is NOT the extraction engine (Member 1 owns that). It only answers
"is this a readable, machine-readable PDF that is worth sending downstream?"
"""
from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass, field, replace

MAX_FILE_MB = 200      # keep in step with .streamlit/config.toml
LARGE_FILE_MB = 50
TEXT_SAMPLE_PAGES = 20
MIN_CHARS_PER_TEXT_PAGE = 20


@dataclass
class UploadCheck:
    file_name: str
    sha256: str
    size: int
    ok: bool
    code: str = "ok"
    message: str = "Passed frontend validation."
    page_count: int | None = None
    warnings: list[str] = field(default_factory=list)
    data: bytes = field(default=b"", repr=False)

    @property
    def key(self) -> str:
        return f"{self.sha256}:{self.file_name}"


def _sample_indices(total: int, limit: int) -> list[int]:
    if total <= limit:
        return list(range(total))
    step = (total - 1) / (limit - 1)
    return sorted({round(i * step) for i in range(limit)})


def check_file(file_name: str, data: bytes) -> UploadCheck:
    digest = hashlib.sha256(data).hexdigest()
    base = UploadCheck(file_name, digest, len(data), ok=False, data=data)

    def reject(code: str, message: str, **extra) -> UploadCheck:
        return replace(base, ok=False, code=code, message=message, data=b"", **extra)

    if not file_name.lower().endswith(".pdf"):
        return reject("not_pdf_extension", "Only .pdf files are accepted.")
    if not data:
        return reject("empty", "The file is empty (0 bytes).")
    size_mb = len(data) / (1024 * 1024)
    if size_mb > MAX_FILE_MB:
        return reject("too_large", f"File is {size_mb:.0f} MB; the limit is {MAX_FILE_MB} MB.")
    if b"%PDF-" not in data[:1024]:
        return reject("not_pdf_content", "The content is not a PDF (a renamed non-PDF file?).")

    try:
        from pypdf import PdfReader
    except ImportError:
        return reject("missing_dependency", "The 'pypdf' package is not installed.")

    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted:
            # Many published reports only restrict printing/copying and open
            # with an empty password. Anything else needs the user.
            try:
                opened = bool(reader.decrypt(""))
            except Exception as exc:  # e.g. AES support missing
                return reject("password", f"Encrypted PDF that could not be opened ({type(exc).__name__}).")
            if not opened:
                return reject("password", "Password-protected PDF. Upload an unprotected copy.")
        page_count = len(reader.pages)
    except Exception as exc:
        return reject("corrupt", f"Corrupt or unreadable PDF ({type(exc).__name__}).")

    if page_count == 0:
        return reject("no_pages", "The PDF contains no pages.", page_count=0)

    indices = _sample_indices(page_count, TEXT_SAMPLE_PAGES)
    with_text = failures = 0
    for index in indices:
        try:
            text = reader.pages[index].extract_text() or ""
        except Exception:
            failures += 1
            continue
        if len("".join(text.split())) >= MIN_CHARS_PER_TEXT_PAGE:
            with_text += 1

    if failures == len(indices):
        return reject("corrupt", "No sampled page could be read; the PDF appears damaged.",
                      page_count=page_count)
    if with_text == 0:
        return reject(
            "no_text",
            "No extractable text on the sampled pages (scanned PDF?). "
            "Choose a machine-readable report.",
            page_count=page_count,
        )

    warnings = []
    if with_text < len(indices) / 2:
        warnings.append(f"Only {with_text} of {len(indices)} sampled pages contain text; "
                        "the report may be partly scanned.")
    if failures:
        warnings.append(f"{failures} sampled page(s) could not be read.")
    if size_mb > LARGE_FILE_MB:
        warnings.append(f"Large file ({size_mb:.0f} MB); processing may be slow.")
    return replace(base, ok=True, page_count=page_count, warnings=warnings)


def check_batch(files: list[tuple[str, bytes]], cache: dict | None = None) -> list[UploadCheck]:
    """Validate several files, rejecting repeated content and clashing names."""
    results: list[UploadCheck] = []
    seen_hashes: dict[str, str] = {}
    seen_names: set[str] = set()
    for name, data in files:
        key = (name, hashlib.sha256(data).hexdigest())
        check = cache.get(key) if cache is not None else None
        if check is None:
            check = check_file(name, data)
            if cache is not None:
                cache[key] = check
        if check.sha256 in seen_hashes:
            check = replace(check, ok=False, code="duplicate", data=b"", warnings=[],
                            message=f"Duplicate of '{seen_hashes[check.sha256]}' (identical content).")
        elif check.ok and name.casefold() in seen_names:
            check = replace(check, ok=False, code="name_conflict", data=b"", warnings=[],
                            message="Another file with the same name but different content was "
                                    "uploaded. Rename one so that citations stay unambiguous.")
        elif check.ok:
            seen_hashes[check.sha256] = name
            seen_names.add(name.casefold())
        results.append(check)
    return results
