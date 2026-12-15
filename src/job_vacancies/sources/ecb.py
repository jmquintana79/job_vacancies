"""ECB euro reference exchange rates, to show in euros the salaries in other currencies.

Data API of the European Central Bank, free and without a key: one rate per working day, in units
of the currency per euro. The rate of the day each ad was published is saved once, by ad id, next
to the Jooble snapshots, so a conversion never changes afterwards.
Docs: https://data.ecb.europa.eu/help/api/data. Checked on 2026-12-15.
"""

import io
import logging
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

from job_vacancies.config import source_dir
from job_vacancies.currency import foreign_currency
from job_vacancies.storage import save_table

logger = logging.getLogger(__name__)

URL_TEMPLATE = "https://data-api.ecb.europa.eu/service/data/EXR/D.{currencies}.EUR.SP00.A"

# Rates of the saved ads, inside the folder of Jooble
RATES_FILE = "exchange_rates.parquet"
RATE_COLUMNS = ["id", "currency", "rate", "rate_date"]

# There is no rate on weekends and holidays: the last one before the ad is used
MARGIN_DAYS = 10

TIMEOUT = 60


def parse(text: str) -> pd.DataFrame:
    """Parse the CSV answer of the API.

    Args:
        text: Body of the response.

    Returns:
        Columns ``currency``, ``rate_date`` and ``rate``, sorted by date.
    """
    table = pd.read_csv(io.StringIO(text))
    rates = pd.DataFrame(
        {
            "currency": table["CURRENCY"],
            "rate_date": pd.to_datetime(table["TIME_PERIOD"]),
            "rate": pd.to_numeric(table["OBS_VALUE"], errors="coerce"),
        }
    )
    return rates.dropna().sort_values("rate_date").reset_index(drop=True)


def download(currencies: list[str], start: date, end: date) -> pd.DataFrame:
    """Download the daily rates of some currencies.

    Args:
        currencies: ISO codes.
        start: First day.
        end: Last day.

    Returns:
        The parsed rates (see ``parse``).
    """
    url = URL_TEMPLATE.format(currencies="+".join(currencies))
    params = {
        "format": "csvdata",
        "detail": "dataonly",
        "startPeriod": start.isoformat(),
        "endPeriod": end.isoformat(),
    }
    response = requests.get(url, params=params, timeout=TIMEOUT)
    response.raise_for_status()
    return parse(response.text)


def load(folder: Path | None = None) -> pd.DataFrame:
    """Load the saved rate of each ad.

    Args:
        folder: Folder of the Jooble data (default: ``data/raw/jooble``).

    Returns:
        Columns ``RATE_COLUMNS``; empty if none was saved.
    """
    path = (folder or source_dir("jooble")) / RATES_FILE
    return pd.read_parquet(path) if path.is_file() else pd.DataFrame(columns=RATE_COLUMNS)


def update(ads: pd.DataFrame, folder: Path | None = None) -> Path | None:
    """Save the rate of the publication day of the ads that still have none.

    Args:
        ads: Saved ads, with ``id``, ``salary``, ``updated`` and ``date`` (day of the download,
            used when the ad has no publication date).
        folder: Folder of the Jooble data (default: ``data/raw/jooble``).

    Returns:
        The file written, or ``None`` if no ad needed a rate.
    """
    folder = folder or source_dir("jooble")
    saved = load(folder)
    pending = ads.assign(currency=ads["salary"].map(foreign_currency))
    pending = pending[pending["currency"].notna() & ~pending["id"].isin(saved["id"])]
    if pending.empty:
        return None
    days = pending["updated"].fillna(pending["date"]).dt.normalize()
    rates = download(
        sorted(pending["currency"].unique()),
        days.min().date() - timedelta(days=MARGIN_DAYS),
        days.max().date(),
    )
    rows = []
    for ad_id, currency, day in zip(pending["id"], pending["currency"], days, strict=True):
        known = rates[(rates["currency"] == currency) & (rates["rate_date"] <= day)]
        if not known.empty:
            last = known.iloc[-1]
            rows.append((ad_id, currency, last["rate"], last["rate_date"]))
    if not rows:
        return None
    new = pd.DataFrame(rows, columns=RATE_COLUMNS)
    logger.info("Exchange rates saved for %d ads", len(new))
    table = new if saved.empty else pd.concat([saved, new], ignore_index=True)
    return save_table(table, folder / RATES_FILE)
