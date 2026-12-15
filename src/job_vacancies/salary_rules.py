"""What to do with the ads whose salary is by the hour, by the day or too low.

Jobs paid by the hour are dropped, both before saving a download and on reading. Amounts by the
day or under the minimum a month are nearly always a benefit that Jooble takes for the salary (a
meal voucher, 136 € a month for working from home), so those ads stay without a salary. The
snapshots keep the published text: it is only left blank on reading (``ads.load``).
"""

import re

import pandas as pd

from job_vacancies.currency import foreign_currency
from job_vacancies.enrichment import AMOUNT, to_number
from job_vacancies.text import normalize_text

# Gross euros a month below which the amount is not taken for a salary
MIN_MONTHLY_SALARY = 1000

_PER = r"(/|\bpor |\bal |\bper |\ba )\s*"
_BY_HOUR = re.compile(rf"{_PER}(hora|hour|h)\b|\bhourly")
_BY_DAY = re.compile(rf"{_PER}(dia|jornada|day)\b|\b(diari|daily)")
# Periods of a salary and how many of them make a month
_PERIODS: tuple[tuple[re.Pattern[str], float], ...] = (
    (re.compile(r"\bmes|mensual|month"), 1),
    (re.compile(r"seman|week"), 52 / 12),
    (re.compile(r"\bano|anual|year|annual"), 1 / 12),
)


def paid_by_hour(salary: object) -> bool:
    """Whether a salary is by the hour.

    Args:
        salary: Salary as written in the ad, or missing.

    Returns:
        ``True`` if it is.
    """
    return isinstance(salary, str) and bool(_BY_HOUR.search(normalize_text(salary)))


def doubtful_salary(salary: object, salary_eur: object = None) -> bool:
    """Whether an amount is probably not the salary: by the day, or under the minimum a month.

    Args:
        salary: Salary as written in the ad, or missing.
        salary_eur: The same in euros when it is in another currency (``currency.add_euros``).

    Returns:
        ``True`` if it is doubtful. Of a range, the maximum counts. An amount in another currency
        and without a conversion yet, or without a period, cannot be judged: ``False``.
    """
    if not isinstance(salary, str):
        return False
    if _BY_DAY.search(normalize_text(salary)):
        return True
    if foreign_currency(salary) is not None:
        if not isinstance(salary_eur, str):
            return False
        salary = salary_eur
    text = normalize_text(salary)
    amounts = [to_number(a) for a in AMOUNT.findall(text.replace(" ", ""))]
    per_month = next((factor for period, factor in _PERIODS if period.search(text)), None)
    return bool(amounts) and per_month is not None and max(amounts) * per_month < MIN_MONTHLY_SALARY


def drop_paid_by_hour(ads: pd.DataFrame) -> pd.DataFrame:
    """Drop the ads paid by the hour.

    Args:
        ads: Ads with ``salary``.

    Returns:
        The other ads.
    """
    return ads[~ads["salary"].map(paid_by_hour).astype(bool)].reset_index(drop=True)


def blank_doubtful(ads: pd.DataFrame) -> pd.DataFrame:
    """Leave without a salary the ads with a doubtful one (see ``doubtful_salary``).

    Args:
        ads: Ads with ``salary`` and ``salary_eur``.

    Returns:
        A copy of the same ads.
    """
    pairs = zip(ads["salary"], ads["salary_eur"], strict=True)
    doubtful = pd.Series([doubtful_salary(*pair) for pair in pairs], index=ads.index, dtype=bool)
    columns = ["salary", "salary_eur"]
    return ads.assign(**{column: ads[column].mask(doubtful, None) for column in columns})
