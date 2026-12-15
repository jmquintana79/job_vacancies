"""Words of a company name that give its sector, kept in ``reference/sector_keywords.csv``.

The user adds them when Wikidata and the built-in rules do not know a company. They win over
everything except the ``manual`` rows of ``companies.csv`` (see ``companies.py``).
"""

import logging
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from job_vacancies.config import REFERENCE_DIR
from job_vacancies.text import normalize_text, synonyms_regex

logger = logging.getLogger(__name__)

SECTOR_KEYWORDS_FILE = REFERENCE_DIR / "sector_keywords.csv"
COLUMNS = ["keyword", "sector"]


@dataclass(frozen=True)
class SectorKeyword:
    """A word or phrase of a company name and the sector it implies.

    Attributes:
        keyword: Plain text (see ``text.synonym_pattern``): whole words only.
        sector: One of ``companies.SECTORS``.
        regex: Compiled keyword, for normalized text.
    """

    keyword: str
    sector: str
    regex: re.Pattern[str]


def load(path: Path | None = None) -> list[SectorKeyword]:
    """Read the keywords.

    Args:
        path: Keywords CSV (default: ``reference/sector_keywords.csv``).

    Returns:
        The keywords, or an empty list if there is no file. Invalid rows are skipped with a
        warning.
    """
    path = path or SECTOR_KEYWORDS_FILE
    if not path.is_file():
        return []
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = set(COLUMNS) - set(table.columns)
    if missing:
        raise ValueError(f"{path} needs the columns {', '.join(COLUMNS)}")
    keywords = []
    for row in table.to_dict("records"):
        keyword, sector = str(row["keyword"]).strip(), str(row["sector"]).strip()
        regex = synonyms_regex([keyword])
        if regex is None or not sector:
            logger.warning("Skipped a row of %s without keyword or sector: %s", path.name, row)
            continue
        keywords.append(SectorKeyword(keyword, sector, regex))
    return keywords


def save(keywords: Iterable[SectorKeyword], path: Path | None = None) -> Path:
    """Write the keywords in alphabetical order.

    Args:
        keywords: Keywords to write.
        path: Keywords CSV (default: ``reference/sector_keywords.csv``).

    Returns:
        The path written.
    """
    path = path or SECTOR_KEYWORDS_FILE
    rows = [
        [k.keyword, k.sector] for k in sorted(keywords, key=lambda k: normalize_text(k.keyword))
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=COLUMNS).to_csv(path, index=False)
    return path


def find(names: Iterable[str], keywords: Iterable[SectorKeyword]) -> SectorKeyword | None:
    """Keyword found in any of the names of a company.

    Args:
        names: The name of the company and its aliases.
        keywords: Keywords (see ``load``).

    Returns:
        The longest keyword found (the most specific), or ``None``.
    """
    texts = [normalize_text(name) for name in names]
    found = [k for k in keywords if any(k.regex.search(text) for text in texts)]
    return max(found, key=lambda k: len(k.keyword), default=None)


def add(
    keyword: str,
    sector: str,
    sectors: Sequence[str],
    force: bool = False,
    path: Path | None = None,
) -> tuple[SectorKeyword, bool]:
    """Add a keyword.

    Args:
        keyword: Word or phrase of the company name.
        sector: Its sector (case and accents do not matter).
        sectors: Valid sectors.
        force: Change the sector of a keyword that already exists.
        path: Keywords CSV (default: ``reference/sector_keywords.csv``).

    Returns:
        The keyword as saved and whether the file changed.

    Raises:
        ValueError: If the keyword or the sector is not valid, or the keyword already has
            another sector and ``force`` is not set.
    """
    keyword = " ".join(keyword.split())
    regex = synonyms_regex([keyword])
    if regex is None:
        raise ValueError(f"Not a valid keyword: {keyword!r}")
    canonical = {normalize_text(s): s for s in sectors}.get(normalize_text(sector.strip()))
    if canonical is None:
        raise ValueError(f"Unknown sector {sector!r}. Use one of: {', '.join(sectors)}")
    keywords = load(path)
    current = next(
        (k for k in keywords if normalize_text(k.keyword) == normalize_text(keyword)), None
    )
    if current is not None:
        if current.sector == canonical:
            return current, False
        if not force:
            raise ValueError(
                f"{current.keyword!r} already exists with the sector {current.sector}. "
                "Use --force to change it"
            )
    new = SectorKeyword(keyword, canonical, regex)
    save([k for k in keywords if k is not current] + [new], path)
    return new, True
