"""Update of the historical sources (Indeed, Eurostat, INE) with safety checks.

``update_all`` only downloads a source when new data is possible (see ``freshness``), never
stops because one source fails, and tells in the terminal what happened with each one.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import requests

from job_vacancies import freshness
from job_vacancies.config import source_dir
from job_vacancies.sources import eurostat, indeed, ine

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class HistorySource:
    """A historical source: how to update it and where its last period is."""

    name: str
    cadence: freshness.Cadence
    update: Callable[[], object]
    # Local file whose ``date`` column gives the last period held
    main_file: str


SOURCES: tuple[HistorySource, ...] = (
    HistorySource("indeed", "weekly", indeed.update, "job_postings_ES.parquet"),
    HistorySource("eurostat", "quarterly", eurostat.update, f"{eurostat.DATASET}_ES.parquet"),
    HistorySource("ine", "quarterly", ine.update, "vacancies_by_region.parquet"),
)


def last_period(path: Path) -> date | None:
    """Return the last ``date`` of a saved table, or ``None`` if there is no file.

    Args:
        path: Parquet file with a ``date`` column.

    Returns:
        The most recent date in the file.
    """
    if not path.is_file():
        return None
    dates = pd.read_parquet(path, columns=["date"])["date"]
    return None if dates.empty else pd.Timestamp(dates.max()).date()


@dataclass
class UpdateResult:
    """Outcome of the update of one source."""

    name: str
    status: str  # "updated", "unchanged", "skipped" or "failed"
    message: str


def update_source(
    source: HistorySource, force: bool = False, today: date | None = None
) -> UpdateResult:
    """Update one source if new data is possible, without raising on network errors.

    Args:
        source: Source to update.
        force: Download even if no new data is expected.
        today: Day of the run (default: today).

    Returns:
        What happened, also logged.
    """
    today = today or date.today()
    folder = source_dir(source.name)
    state = freshness.load_state(folder)
    # The data may exist without a state file (first run with this version)
    if state.last_period is None:
        state.last_period = last_period(folder / source.main_file)
    due, reason = freshness.is_due(state, source.cadence, today)
    if not due and not force:
        logger.info("%s: skipped, %s", source.name, reason)
        return UpdateResult(source.name, "skipped", reason)

    before = state.last_period
    try:
        source.update()
    except (requests.RequestException, ValueError, KeyError) as error:
        # Network errors and unexpected answers: keep the local data and go on
        logger.warning("%s: download failed, local data kept (%s)", source.name, error)
        return UpdateResult(source.name, "failed", str(error))

    after = last_period(folder / source.main_file)
    freshness.save_state(folder, freshness.SourceState(datetime.now(), after))
    if before is not None and after == before:
        message = f"no new data yet (still until {after})"
        logger.info("%s: %s", source.name, message)
        return UpdateResult(source.name, "unchanged", message)
    message = f"new data until {after} (before: {before or 'none'})"
    logger.info("%s: %s", source.name, message)
    return UpdateResult(source.name, "updated", message)


def update_all(force: bool = False, today: date | None = None) -> list[UpdateResult]:
    """Update every historical source (see ``update_source``).

    Args:
        force: Download even if no new data is expected.
        today: Day of the run (default: today).

    Returns:
        One result per source.
    """
    return [update_source(source, force=force, today=today) for source in SOURCES]
