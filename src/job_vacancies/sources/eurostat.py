"""Eurostat job vacancy statistics (dataset ``jvs_q_nace2``).

Quarterly job vacancies, occupied posts and vacancy rate by economic activity (NACE Rev. 2)
and company size. National level only: Eurostat does not break this dataset down by region.
Source: https://ec.europa.eu/eurostat/databrowser/view/jvs_q_nace2/default/table
"""

import itertools
import logging
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from job_vacancies.config import source_dir
from job_vacancies.storage import save_table

logger = logging.getLogger(__name__)

SOURCE = "eurostat"

DATASET = "jvs_q_nace2"

URL_TEMPLATE = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{dataset}"

TIMEOUT = 120


def parse_jsonstat(data: dict[str, Any]) -> pd.DataFrame:
    """Flatten a JSON-stat 2.0 response into a long table.

    JSON-stat stores the values in a flat dictionary keyed by the position in the row-major
    product of all the dimensions; missing combinations are simply absent.

    Args:
        data: Decoded JSON-stat response of the Eurostat API.

    Returns:
        One row per available value: a column per dimension (category codes) plus ``value``.
    """
    dims: list[str] = data["id"]
    codes = []
    for dim in dims:
        index: dict[str, int] = data["dimension"][dim]["category"]["index"]
        codes.append(sorted(index, key=index.__getitem__))
    values: dict[str, float] = data["value"]
    rows = [
        (*combination, values[str(position)])
        for position, combination in enumerate(itertools.product(*codes))
        if str(position) in values
    ]
    return pd.DataFrame(rows, columns=[*dims, "value"])


def download(geo: str = "ES", dataset: str = DATASET) -> pd.DataFrame:
    """Download a Eurostat dataset filtered by country.

    Args:
        geo: Country code used by Eurostat (``ES`` for Spain).
        dataset: Dataset code.

    Returns:
        Long table (see ``parse_jsonstat``) with ``time`` also as a quarter-start ``date``.
    """
    url = URL_TEMPLATE.format(dataset=dataset)
    logger.info("Downloading %s for %s", dataset, geo)
    response = requests.get(url, params={"geo": geo, "lang": "EN"}, timeout=TIMEOUT)
    response.raise_for_status()
    df = parse_jsonstat(response.json())
    # "2025-Q3" -> 2025-07-01
    df["date"] = pd.PeriodIndex(df["time"].str.replace("-", ""), freq="Q").start_time
    return df


def update(geo: str = "ES", folder: Path | None = None) -> Path:
    """Download the full dataset and overwrite the local copy (Eurostat revises past values).

    Args:
        geo: Country code used by Eurostat.
        folder: Destination folder (default: ``data/raw/eurostat``).

    Returns:
        Path of the saved parquet file.
    """
    folder = folder or source_dir(SOURCE)
    return save_table(download(geo), folder / f"{DATASET}_{geo}.parquet")
