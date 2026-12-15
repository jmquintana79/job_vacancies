"""Salaries in other currencies: shown in euros, never mixed with the salaries in euros.

A salary in pounds or dollars belongs to the market of another country, so it stays out of the
salary statistics (``enrichment.parse_salary`` only reads euros). The conversion is a help to
compare the ads of the tables.
"""

import math
import re

import pandas as pd

from job_vacancies.enrichment import AMOUNT, to_number
from job_vacancies.text import normalize_text

_EURO = re.compile(r"€|\beur(os?)?\b")

# ISO code of each currency and how the ads write it. A bare "$" is read as US dollars
CURRENCIES: dict[str, re.Pattern[str]] = {
    "GBP": re.compile(r"£|\bgbp\b|\b(pounds?|libras?)\b"),
    "USD": re.compile(r"\$|\busd\b|\b(dollars?|dolar(es)?)\b"),
    "CHF": re.compile(r"\bchf\b|\bfrancos? suizos?\b"),
}


def foreign_currency(salary: object) -> str | None:
    """Currency of a published salary when it is not the euro.

    Args:
        salary: Salary as written in the ad.

    Returns:
        One of ``CURRENCIES``, or ``None`` if it is in euros, missing or names no currency.
    """
    if not isinstance(salary, str):
        return None
    text = normalize_text(salary)
    if _EURO.search(text):
        return None
    return next((code for code, pattern in CURRENCIES.items() if pattern.search(text)), None)


def _round(value: float) -> int:
    """Round to three significant figures: more would look exact, and it is an estimate."""
    if value <= 0:
        return 0
    return int(round(value, 2 - math.floor(math.log10(value)))) if value >= 100 else round(value)


def to_euros(salary: str, rate: float) -> str | None:
    """Write a salary in euros, keeping its period: "93200 £/año" gives "≈ 112.000 €/año".

    Args:
        salary: Salary as written in the ad, in another currency.
        rate: Units of that currency per euro, as the ECB publishes it.

    Returns:
        The approximate text, or ``None`` if the salary has no amount.
    """
    amounts = [to_number(a) / rate for a in AMOUNT.findall(salary.lower().replace(" ", ""))]
    if not amounts:
        return None
    ends = dict.fromkeys(f"{_round(a):,}".replace(",", ".") for a in (min(amounts), max(amounts)))
    period = re.search(r"/\s*([^\W\d_]+)", salary)
    return f"≈ {'-'.join(ends)} €" + (f"/{period.group(1)}" if period else "")


def add_euros(ads: pd.DataFrame, rates: pd.DataFrame) -> pd.DataFrame:
    """Add ``salary_eur``: the salaries in other currencies written in euros.

    Args:
        ads: Ads with ``id`` and ``salary``.
        rates: Rate of each ad (see ``sources.ecb.update``).

    Returns:
        A copy with ``salary_eur``, missing for the other ads and for those without a rate yet.
    """
    by_id = dict(zip(rates["id"], rates["rate"], strict=True)) if not rates.empty else {}
    texts = [
        to_euros(salary, by_id[ad_id]) if foreign_currency(salary) and ad_id in by_id else None
        for ad_id, salary in zip(ads["id"], ads["salary"], strict=True)
    ]
    return ads.assign(salary_eur=pd.Series(texts, index=ads.index, dtype=object))
