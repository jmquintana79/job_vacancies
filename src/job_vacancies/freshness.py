"""Safety checks that avoid useless downloads: is new data possible yet?

Each source keeps a small ``_state.json`` in its raw data folder with the last check and the
last period it holds. Before downloading, ``is_due`` compares that state with the publication
pace of the source:

- ``weekly`` (Indeed): Hiring Lab refreshes its files once a week, so one check a week is enough.
- ``quarterly`` (Eurostat, INE): the next quarter cannot be out before its end plus the usual
  publication lag, so nothing is downloaded until then.

In both cases a source that was checked less than ``RECHECK_DAYS`` ago is skipped, so a late
publication is not requested again and again.
"""

import json
import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Literal

import pandas as pd

logger = logging.getLogger(__name__)

STATE_FILE = "_state.json"

Cadence = Literal["weekly", "quarterly"]

# Days without checking a source again (Hiring Lab refreshes weekly)
RECHECK_DAYS = 7

# Usual delay between the end of a quarter and its publication. INE published 2025-Q3 on
# 2025-12-16 and 2026-Q1 on 2026-06-16, i.e. about 77 days later; 70 leaves some margin
QUARTER_LAG_DAYS = 70


@dataclass
class SourceState:
    """What is known of a source without downloading it again."""

    checked_at: datetime | None = None
    last_period: date | None = None


def load_state(folder: Path) -> SourceState:
    """Read the state of a source; empty if it was never checked.

    Args:
        folder: Raw data folder of the source.

    Returns:
        The saved state.
    """
    path = folder / STATE_FILE
    if not path.is_file():
        return SourceState()
    data = json.loads(path.read_text())
    return SourceState(
        checked_at=datetime.fromisoformat(data["checked_at"]) if data.get("checked_at") else None,
        last_period=date.fromisoformat(data["last_period"]) if data.get("last_period") else None,
    )


def save_state(folder: Path, state: SourceState) -> None:
    """Write the state of a source.

    Args:
        folder: Raw data folder of the source.
        state: State to save.
    """
    folder.mkdir(parents=True, exist_ok=True)
    data = {
        "checked_at": state.checked_at.isoformat() if state.checked_at else None,
        "last_period": state.last_period.isoformat() if state.last_period else None,
    }
    (folder / STATE_FILE).write_text(json.dumps(data, indent=2) + "\n")


def next_release(last_period: date, cadence: Cadence) -> date:
    """Earliest date on which data after ``last_period`` can be published.

    Args:
        last_period: Last period held locally (a day for weekly sources, a quarter start for
            quarterly ones).
        cadence: Publication pace of the source.

    Returns:
        The day from which a new download makes sense.
    """
    if cadence == "weekly":
        return last_period + timedelta(days=1)
    next_quarter = pd.Timestamp(last_period) + pd.DateOffset(months=3)
    quarter_end = next_quarter + pd.DateOffset(months=3) - pd.Timedelta(days=1)
    return (quarter_end + pd.Timedelta(days=QUARTER_LAG_DAYS)).date()


def is_due(state: SourceState, cadence: Cadence, today: date) -> tuple[bool, str]:
    """Decide whether a source may have new data.

    Args:
        state: Saved state of the source.
        cadence: Publication pace of the source.
        today: Day of the run.

    Returns:
        Whether to download, and the reason in one line (for the terminal).
    """
    if state.last_period is None:
        return True, "no local data yet"
    expected = next_release(state.last_period, cadence)
    if today < expected:
        return False, (
            f"up to date (data until {state.last_period}); next data not expected before "
            f"{expected}"
        )
    if state.checked_at is not None and today - state.checked_at.date() < timedelta(
        days=RECHECK_DAYS
    ):
        return False, (
            f"checked on {state.checked_at:%Y-%m-%d} (data until {state.last_period}); "
            f"next check from {state.checked_at.date() + timedelta(days=RECHECK_DAYS)}"
        )
    return True, f"new data possible after {state.last_period}"
