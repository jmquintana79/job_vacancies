"""INE quarterly labour cost survey (ETCL): job vacancies.

Two tables of the INEbase JSON API (Tempus), both quarterly since 2013-Q3:

- ``6064``: vacancies by autonomous community (Comunidad de Madrid included), all sectors.
- ``6048``: vacancies by section of activity (CNAE-2009), Spain as a whole.

INE does not cross region and sector. Source:
https://www.ine.es/dyngs/INEbase/operacion.htm?c=Estadistica_C&cid=1254736045053
"""

import logging
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from job_vacancies.config import source_dir
from job_vacancies.storage import save_table

logger = logging.getLogger(__name__)

SOURCE = "ine"

URL_TEMPLATE = "https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/{table}"

# Table id -> name of the column holding the first part of the series name
TABLES = {6064: "region", 6048: "sector"}

# Without ``nult`` the API sometimes answers with an empty body; 200 quarters covers it all
LAST_PERIODS = 200

# INE period ids of the quarters: 19 = Q1 ... 22 = Q4
QUARTER_PERIODS = {19: 1, 20: 2, 21: 3, 22: 4}

TIMEOUT = 120


def parse_table(series: list[dict[str, Any]], label: str) -> pd.DataFrame:
    """Flatten the series of a Tempus table into a long table.

    The series names look like ``"Madrid, Comunidad de. Industria, construcción y servicios
    (...). Puestos de trabajo vacantes en un CCC. Total."``: the first part (before ``". "``)
    is the region or the sector, the national total being ``"Total Nacional"``.

    Args:
        series: Decoded response of ``DATOS_TABLA``.
        label: Name of the column for the first part of the series name.

    Returns:
        Columns ``date`` (quarter start), ``year``, ``quarter``, ``label`` and ``vacancies``.
    """
    rows = []
    for item in series:
        parts = item["Nombre"].split(". ")
        # Regional table: the region is the first part; sector table: "Total Nacional. <sector>"
        name = parts[1] if label == "sector" else parts[0]
        for point in item["Data"]:
            quarter = QUARTER_PERIODS.get(point["FK_Periodo"])
            if quarter is None or point["Valor"] is None or point.get("Secreto"):
                continue
            rows.append((point["Anyo"], quarter, name, float(point["Valor"])))
    df = pd.DataFrame(rows, columns=["year", "quarter", label, "vacancies"])
    df["date"] = pd.to_datetime(
        pd.DataFrame({"year": df["year"], "month": (df["quarter"] - 1) * 3 + 1, "day": 1})
    )
    columns = ["date", "year", "quarter", label, "vacancies"]
    return df[columns].sort_values([label, "date"]).reset_index(drop=True)


def download(table: int) -> pd.DataFrame:
    """Download one of the ``TABLES`` of the INE API.

    Args:
        table: Table id, e.g. ``6064``.

    Returns:
        The parsed table (see ``parse_table``).
    """
    url = URL_TEMPLATE.format(table=table)
    logger.info("Downloading INE table %d", table)
    response = requests.get(url, params={"nult": LAST_PERIODS}, timeout=TIMEOUT)
    response.raise_for_status()
    return parse_table(response.json(), TABLES[table])


def update(folder: Path | None = None) -> list[Path]:
    """Download every table and overwrite the local copies (INE revises past values).

    Args:
        folder: Destination folder (default: ``data/raw/ine``).

    Returns:
        Paths of the saved parquet files.
    """
    folder = folder or source_dir(SOURCE)
    return [
        save_table(download(table), folder / f"vacancies_by_{label}.parquet")
        for table, label in TABLES.items()
    ]
