"""PDF parsing with PyMuPDF. No database or S3 here."""

from collections.abc import Iterator
from contextlib import contextmanager
from threading import Lock

import pymupdf

# PyMuPDF isn't thread-safe, and the web server handles requests in threads.
_lock = Lock()

# MuPDF's own errors derive from Exception, not RuntimeError.
_MUPDF_ERRORS = (RuntimeError, ValueError, pymupdf.mupdf.FzErrorBase)


class PdfError(Exception):
    """The PDF can't be used. The message is shown to the reviewer."""


def looks_like_pdf(data: bytes) -> bool:
    # Readers accept a little junk before the header, so don't insist on byte 0.
    return b"%PDF-" in data[:1024]


@contextmanager
def _open(data: bytes) -> Iterator[pymupdf.Document]:
    # Damage can surface at any step (opening, counting or reading pages), so errors from
    # the caller's block are translated too.
    with _lock:
        try:
            document = pymupdf.open(stream=data, filetype="pdf")
            try:
                if document.needs_pass:
                    raise PdfError("This PDF is password-protected. Upload an unlocked copy.")
                if document.page_count == 0:
                    raise PdfError("This PDF has no pages.")
                yield document
            finally:
                document.close()
        except _MUPDF_ERRORS as exc:
            raise PdfError("This PDF is damaged and can't be read.") from exc


def check_pdf(data: bytes) -> None:
    """Raise PdfError if the PDF can't be opened."""
    with _open(data):
        pass


def _clean(text: str) -> str:
    # PostgreSQL can't store NUL characters or lone surrogates.
    return text.replace("\x00", "").encode("utf-8", "replace").decode("utf-8")


def extract_pages(data: bytes) -> list[str]:
    """Text of every page, in order. Blank pages are kept so numbering matches the PDF."""
    with _open(data) as document:
        pages = [_clean(document[index].get_text()) for index in range(document.page_count)]
    if not any(page.strip() for page in pages):
        raise PdfError("No text found in this PDF. It may be a scan.")
    return pages
