"""Saved Jooble ads, as every command and the dashboard use them.

The snapshots keep what was downloaded; here the salaries in other currencies get their euros,
the jobs paid by the hour are left out and the doubtful salaries are blanked.
"""

from pathlib import Path

import pandas as pd

from job_vacancies.config import source_dir
from job_vacancies.currency import add_euros
from job_vacancies.salary_rules import blank_doubtful, drop_paid_by_hour
from job_vacancies.sources import ecb
from job_vacancies.storage import load_snapshots


def load(folder: Path | None = None) -> pd.DataFrame:
    """Load the saved ads, with ``salary_eur`` and the salary rules applied.

    Args:
        folder: Folder of the Jooble data (default: ``data/raw/jooble``).

    Returns:
        The ads; empty before the first download.
    """
    folder = folder or source_dir("jooble")
    ads = load_snapshots(folder / "ads")
    return ads if ads.empty else blank_doubtful(drop_paid_by_hour(add_euros(ads, ecb.load(folder))))
