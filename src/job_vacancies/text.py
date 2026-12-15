"""Text matching shared by the dictionaries: normalization and plain-text synonyms."""

import re
import unicodedata

# Between the words of a synonym: "power bi" also finds "PowerBI" and "power-bi"
_SEPARATOR = r"[\s_/.-]*"


def normalize_text(text: str) -> str:
    """Lower-case the text and strip the accents, so "Híbrido" matches "hibrido".

    Args:
        text: Any text.

    Returns:
        The normalized text.
    """
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def synonym_pattern(synonym: str) -> str:
    """Turn a synonym written as plain text into a regular expression.

    Case, accents, spaces, hyphens and slashes do not matter and only whole words match ("ing"
    is not in "consulting"). A ``*`` stands for any letters: ``statistic*`` finds "statistics".

    Args:
        synonym: Word or phrase, e.g. ``"Power BI"``.

    Returns:
        Pattern for normalized text (see ``normalize_text``), or ``""`` if the synonym has no
        letters or digits (it would match everything).
    """
    text = normalize_text(synonym).strip()
    if not re.search(r"[^\W_]", text):
        return ""
    if len(text) == 1:
        # One letter needs stricter limits: the "R" of "R&D" or "R-4" is not the language
        return rf"(?<![^\s,/(]){re.escape(text)}(?![^\s,/).])"
    words = [word for word in re.split(r"[\s_/.-]+", text) if word]
    body = _SEPARATOR.join(r"\w*".join(map(re.escape, word.split("*"))) for word in words)
    # "++" and "#" belong to the word, so that "c" is not found in "c++" or "c#"; a single "+"
    # does not ("java+ inglés")
    return rf"(?<!\w){body}(?!\w|#|\+\+)"


def synonyms_regex(synonyms: list[str]) -> re.Pattern[str] | None:
    """Compile several synonyms into one regular expression.

    Args:
        synonyms: Plain-text synonyms (see ``synonym_pattern``).

    Returns:
        The compiled pattern, or ``None`` if no synonym is usable.
    """
    patterns = [pattern for pattern in map(synonym_pattern, synonyms) if pattern]
    return re.compile("|".join(patterns)) if patterns else None
