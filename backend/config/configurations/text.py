"""Text folding, so PDF text and typed text can be compared."""

import re
import unicodedata

_LOOKALIKES: dict[int, str | None] = str.maketrans(
    {
        "\u00ba": "°",  # masculine ordinal
        "\u02da": "°",  # ring above
        "\u2212": "-",  # minus sign
        "\u00ad": "-",  # soft hyphen
        "\u00d7": "x",  # times sign
        # Trademark signs, which NFKC would turn into the letters "TM".
        **dict.fromkeys("\u2122\u2120\u00ae"),
        **dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2015", "-"),
        **dict.fromkeys("\u2018\u2019", "'"),
        **dict.fromkeys("\u201c\u201d", '"'),
    }
)
_INVISIBLE = re.compile("[\u200b\u200c\u200d\u2060\ufeff]")
# A line-break hyphen, whether the break is still there or was copied as a space.
_BROKEN_HYPHEN = re.compile(r"(?<=\w)-\s+(?=\w)")
_LETTER = r"[^\W\d_]"
_LETTER_HYPHEN = re.compile(rf"(?<={_LETTER})-(?={_LETTER})")
_BETWEEN_LETTERS = re.compile(rf"(?<={_LETTER})(?={_LETTER})")


def fold_characters(text: str) -> str:
    """Replace look-alike characters: micro and degree signs, dashes, ligatures, times signs."""
    # NFKC turns the micro sign into a Greek mu and splits ligatures. Translate before it, since
    # it breaks up the degree look-alikes, and after it, since it creates new minus signs.
    text = unicodedata.normalize("NFKC", text.translate(_LOOKALIKES)).translate(_LOOKALIKES)
    return _INVISIBLE.sub("", text)


def _fold(text: str) -> str:
    text = _BROKEN_HYPHEN.sub("-", fold_characters(text))
    return " ".join(text.split()).casefold()


def _quote_pattern(quote: str) -> str:
    # "anti-\nbody" on a page may be "antibody" or "anti-body", so hyphens between letters are
    # optional. Hyphens next to digits carry meaning ("2-8", "IL-6") and must match.
    body = quote.removesuffix("-")
    letters_joined = _LETTER_HYPHEN.sub("", body)
    pattern = "-?".join(re.escape(part) for part in _BETWEEN_LETTERS.split(letters_joined))

    # Match whole words and numbers: not "direct" in "indirect", "50" in "450", "5" in "0.5",
    # or "20" in "-20".
    if body[0].isdigit():
        pattern = r"(?<!\d)(?<!\d[.,])(?<![\s(]-)(?<!^-)" + pattern
    elif body[0].isalpha():
        pattern = rf"(?<!{_LETTER})" + pattern
    if body != quote:  # the quote stops at a hyphen
        pattern += "(?=-)"
    elif body[-1].isdigit():
        pattern += r"(?!\d)(?![.,]\d)"
    elif body[-1].isalpha():
        pattern += rf"(?!{_LETTER})"
    return pattern


def contains_quote(page_text: str, quote: str) -> bool:
    """Whether the quote is on the page, ignoring case, line breaks and look-alikes."""
    folded = _fold(quote)
    if not folded.strip("-"):
        return False
    return re.search(_quote_pattern(folded), _fold(page_text)) is not None
