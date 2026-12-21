"""Saved Jooble ads, as every command and the dashboard use them.

The snapshots keep what was downloaded; here the salaries in other currencies get their euros,
the jobs paid by the hour are left out and the doubtful salaries are blanked. The ads without a
company (nobody knows who is hiring, and many are copies) and those that the user discarded
(``reference/excluded_ads.csv``) are left out too: they stay in the snapshots, so that the next
downloads take them as already saved and do not bring them back.
"""

from pathlib import Path

import pandas as pd

from job_vacancies.config import REFERENCE_DIR, source_dir
from job_vacancies.currency import add_euros
from job_vacancies.salary_rules import blank_doubtful, drop_paid_by_hour
from job_vacancies.sources import ecb
from job_vacancies.storage import load_snapshots


# Snapshots of the searches by keyword, and of every ad of the favorite companies. Kept apart
# because the latter are only for the study of the favorites
SEARCHES = "ads"
COMPANY_ADS = "company_ads"

EXCLUDED_FILE = REFERENCE_DIR / "excluded_ads.csv"


def excluded_ids(path: Path | None = None) -> set[str]:
    """Ids of the ads discarded by the user.

    Args:
        path: CSV with an ``id`` column (default: :data:`EXCLUDED_FILE`).

    Returns:
        The ids; empty if there is no file.
    """
    path = path or EXCLUDED_FILE
    if not path.is_file():
        return set()
    # As text: the ids do not fit in a float
    return set(pd.read_csv(path, dtype=str)["id"].str.strip())


def load(folder: Path | None = None, snapshots: str = SEARCHES) -> pd.DataFrame:
    """Load the saved ads, without those that have no company or were excluded.

    They get ``salary_eur`` and the salary rules.

    Args:
        folder: Folder of the Jooble data (default: ``data/raw/jooble``).
        snapshots: Subfolder of the snapshots, ``SEARCHES`` or ``COMPANY_ADS``.

    Returns:
        The ads; empty before the first download.
    """
    folder = folder or source_dir("jooble")
    ads = load_snapshots(folder / snapshots)
    if ads.empty:
        return ads
    has_company = ads["company"].fillna("").astype(str).str.strip() != ""
    ads = ads[has_company & ~ads["id"].isin(excluded_ids())].reset_index(drop=True)
    return blank_doubtful(drop_paid_by_hour(add_euros(ads, ecb.load(folder))))
