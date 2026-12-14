"""Indeed Hiring Lab job postings index for Spain.

Daily index of the job postings on Indeed, set to 100 on 2020-02-01, published on GitHub under
the CC BY 4.0 licence (credit: Indeed Hiring Lab). Only national level: no data by region.
Source: https://github.com/hiring-lab/job_postings_tracker
"""

import io
import logging
from pathlib import Path

import pandas as pd
import requests

from job_vacancies.config import source_dir
from job_vacancies.storage import save_table

logger = logging.getLogger(__name__)

SOURCE = "indeed"

# Raw CSV of one country; refreshed weekly by Hiring Lab
URL_TEMPLATE = (
    "https://raw.githubusercontent.com/hiring-lab/job_postings_tracker/master/"
    "{country}/aggregate_job_postings_{country}.csv"
)

TIMEOUT = 60


def parse(text: str) -> pd.DataFrame:
    """Parse the Hiring Lab CSV into a typed table.

    Args:
        text: CSV content with columns ``date``, ``jobcountry``, ``indeed_job_postings_index_SA``,
            ``indeed_job_postings_index_NSA`` and ``variable``.

    Returns:
        Table with columns ``date``, ``country``, ``variable``, ``index_sa`` and ``index_nsa``.
    """
    df = pd.read_csv(io.StringIO(text), parse_dates=["date"])
    df = df.rename(
        columns={
            "jobcountry": "country",
            "indeed_job_postings_index_SA": "index_sa",
            "indeed_job_postings_index_NSA": "index_nsa",
        }
    )
    columns = ["date", "country", "variable", "index_sa", "index_nsa"]
    return df[columns].sort_values(["variable", "date"]).reset_index(drop=True)


def download(country: str = "ES") -> pd.DataFrame:
    """Download the job postings index of a country.

    Args:
        country: ISO 3166-1 alpha-2 code used by Hiring Lab.

    Returns:
        The parsed table (see ``parse``).
    """
    url = URL_TEMPLATE.format(country=country)
    logger.info("Downloading %s", url)
    response = requests.get(url, timeout=TIMEOUT)
    response.raise_for_status()
    return parse(response.text)


def update(country: str = "ES", folder: Path | None = None) -> Path:
    """Download the full series and overwrite the local copy (Hiring Lab revises past values).

    Args:
        country: ISO 3166-1 alpha-2 code used by Hiring Lab.
        folder: Destination folder (default: ``data/raw/indeed``).

    Returns:
        Path of the saved parquet file.
    """
    folder = folder or source_dir(SOURCE)
    return save_table(download(country), folder / f"job_postings_{country}.parquet")
