"""Every ad of some companies in Madrid, from the Jooble API.

The searches of ``jooble.py`` only find data science jobs. Here each company is searched by its
name (``companysearch``), whatever the job, to follow how much the favorite companies hire. The
ads go to a folder of their own: they must not mix with the analysis of the market.

Checked on es.jooble.org on 2026-12-16: ``companysearch`` only returns the ads whose company is
exactly the name searched, ignoring case ("Santander" does not find "Banco Santander"), so there
is one search per name. Nothing here is published: the names searched are private.
"""

import json
import logging
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from job_vacancies.ads import COMPANY_ADS
from job_vacancies.config import source_dir
from job_vacancies.salary_rules import drop_paid_by_hour
from job_vacancies.sources import jooble
from job_vacancies.storage import load_snapshots, save_table, snapshot_path
from job_vacancies.text import normalize_text

logger = logging.getLogger(__name__)

# Per name: first and last complete search and whether it has ever had ads. The first search tells
# since when its ads are followed
STATE_FILE = "_companies.json"

# Pages per name: 1,000 ads. The first search of a large company needs several, the next ones one
MAX_PAGES = 10

# A name that has never had ads (often a guess, the name without its legal form) is tried again
# only after some days, to save requests
EMPTY_NAME_DAYS = 7


def load_state(folder: Path | None = None) -> dict[str, dict[str, Any]]:
    """Searches done.

    Args:
        folder: Folder of the Jooble data (default: ``data/raw/jooble``).

    Returns:
        Normalized name -> ``first`` and ``last`` (ISO times of its complete searches) and
        ``found`` (whether any search found ads).
    """
    path = (folder or source_dir(jooble.SOURCE)) / STATE_FILE
    if not path.is_file():
        return {}
    state: dict[str, dict[str, Any]] = json.loads(path.read_text("utf-8"))
    return state


def collect(
    names: Iterable[str],
    location: str = jooble.DEFAULT_LOCATION,
    quota: jooble.Quota | None = None,
    folder: Path | None = None,
    now: datetime | None = None,
    force: bool = False,
) -> Path | None:
    """Save the new ads of some companies in the snapshot of the day.

    Each name is asked only for the ads published since its last search. Those never searched,
    and then those waiting the longest, go first: if the quota runs out, the next run goes on
    with the rest.

    Args:
        names: Names of the companies, as they publish.
        location: Location as written on the Jooble site.
        quota: Request counter (default: a new one, with the limits of a run).
        folder: Folder of the Jooble data (default: ``data/raw/jooble``).
        now: Time of the run (default: now).
        force: Search also the names searched less than an hour ago.

    Returns:
        Path of the snapshot of the day, or ``None`` if there was nothing new.
    """
    folder = folder or source_dir(jooble.SOURCE)
    now = now or datetime.now()
    quota = quota or jooble.Quota(folder / jooble.QUOTA_FILE, today=now.date())
    state = load_state(folder)

    def _last(name: str) -> str:
        return str(state.get(normalize_text(name), {}).get("last", ""))

    def _is_due(name: str) -> bool:
        if force or not _last(name):
            return True
        wait = timedelta(minutes=jooble.MIN_MINUTES_BETWEEN_RUNS)
        if not state[normalize_text(name)]["found"]:
            wait = timedelta(days=EMPTY_NAME_DAYS)
        return now - datetime.fromisoformat(_last(name)) >= wait

    pending = [name for name in dict.fromkeys(names) if _is_due(name)]
    frames = []
    done = 0
    for name in sorted(pending, key=_last):
        if quota.remaining() == 0:
            break
        last = _last(name)
        since: date | None = None
        if last:
            since = datetime.fromisoformat(last).date() - timedelta(days=jooble.OVERLAP_DAYS)
        ads, stopped = jooble.search(name, location, since, MAX_PAGES, quota, company_search=True)
        frames.append(ads.assign(query_company=name))
        if stopped:
            break
        done += 1
        # An incomplete search is not noted down, so that the next run repeats it
        entry = state.setdefault(normalize_text(name), {"first": now.isoformat(), "found": False})
        entry.update(last=now.isoformat(), found=entry["found"] or not ads.empty)
    if done < len(pending):
        logger.warning(
            "%d of %d company names not searched: the next run goes on with them",
            len(pending) - done, len(pending),
        )  # fmt: skip
    path = _save(frames, folder / COMPANY_ADS, now.date())
    # After the ads: if saving them fails, they are asked for again
    if done:
        folder.mkdir(parents=True, exist_ok=True)
        text = json.dumps(state, ensure_ascii=False, indent=1)
        (folder / STATE_FILE).write_text(text + "\n", encoding="utf-8")
    return path


def _save(frames: list[pd.DataFrame], snapshots: Path, day: date) -> Path | None:
    """Add to the snapshot of the day the ads that no snapshot has."""
    if not frames:
        return None
    saved = load_snapshots(snapshots)
    new = drop_paid_by_hour(pd.concat(frames, ignore_index=True).drop_duplicates("id"))
    if not saved.empty:
        new = new[~new["id"].isin(saved["id"])]
    logger.info("%d new ads of the favorite companies", len(new))
    if new.empty:
        return None
    path = snapshot_path(snapshots, day)
    if path.is_file():
        new = pd.concat([pd.read_parquet(path), new], ignore_index=True)
    return save_table(new.reset_index(drop=True), path)
