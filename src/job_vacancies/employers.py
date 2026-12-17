"""Company named in the text of an ad, to detect the ads published under a wrong one.

Some portals put in the company field a company that has nothing to do with the ad: the text says
"Cordis is seeking..." and the field, another name. In the study of the favorite companies that
would give them jobs that are not theirs.
"""

import re
from collections.abc import Iterable

from job_vacancies.companies import normalize_company
from job_vacancies.text import normalize_text

# "Cordis is seeking a...", "Axpe Consulting en Madrid busca un...": only at the start of the text
_EMPLOYER = re.compile(
    r"^\W*(?P<name>[A-Z0-9][\w&.,\- ]{1,45}?)(?:,? (?:en|in|de) [A-ZÁÉÍÓÚ][\w ]+?)?,? "
    r"(?:is (?:currently )?(?:seeking|looking for|hiring|offering|recruiting)|seeks|busca"
    r"|está buscando|ofrece)\b"
)

# Subjects that name no company: "Una empresa líder busca", "A partner company is seeking"
_NO_NAME = re.compile(
    r"^(an?|the|our|we|una?|el|la|se|en|nuestr[oa]|importante|empresa|compania|unknown|madrid"
    r"|estamos|job|descripcion|overview)\b"
)


def named_employer(snippet: object) -> str | None:
    """Company that the text says is hiring.

    Args:
        snippet: Snippet of the ad.

    Returns:
        Its name as written, or ``None`` if the text does not start by naming one.
    """
    match = _EMPLOYER.search(snippet) if isinstance(snippet, str) else None
    if match is None or _NO_NAME.search(normalize_text(match["name"])):
        return None
    return match["name"].strip(" ,")


def is_other_company(snippet: object, names: Iterable[str]) -> bool:
    """Whether the text names a company different from the one of the ad.

    Args:
        snippet: Snippet of the ad.
        names: Names of the company of the ad.

    Returns:
        ``True`` only if the text names a company and it shares neither a whole name nor most of
        its words with ``names``. In doubt, the ad is considered to be of its company.
    """
    employer = named_employer(snippet)
    if employer is None:
        return False
    key = normalize_company(employer)
    words = set(key.split())
    for name in names:
        own = normalize_company(name)
        # Also inside a word: "IndustrialGroup" and the brands made from the name
        if own in key or key in own or 2 * len(words & set(own.split())) > len(words):
            return False
    return True
