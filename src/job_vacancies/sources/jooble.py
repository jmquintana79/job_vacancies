"""Jooble REST API: current job ads, one row per ad.

There is no open ad-by-ad history of vacancies in Madrid, so ``collect_daily`` is meant to run
regularly (by hand, not necessarily every day) and build that history from now on: each run
only asks for the ads published since the previous run and saves the new ones in the snapshot
of the day (see ``storage``).

Needs ``JOOBLE_API_KEY`` in ``.credentials``. Each key belongs to one country site
(``JOOBLE_HOST``): a key requested on jooble.org only returns USA ads, Spain needs one requested
on es.jooble.org. Default limit: 100 requests a day, so a run is capped well below.
Docs: https://jooble.org/api/about. Checked on es.jooble.org on 2026-12-14: ``ResultOnPage``
sets the page size (100 works), ``datecreatedfrom`` (``YYYY-MM-DD``) filters by publication
date, results come sorted by relevance (not by date) and "data scientist" also matches
"científico de datos".
"""

import html
import logging
import math
import re
import json
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from job_vacancies import remote, settings
from job_vacancies.config import source_dir
from job_vacancies.salary_rules import drop_paid_by_hour
from job_vacancies.storage import load_snapshots, save_table, snapshot_path

logger = logging.getLogger(__name__)

SOURCE = "jooble"

# Daily request limit of a default key, and the share one run may spend
DAILY_LIMIT = 100
MAX_DAILY_REQUESTS = 50

# Requests kept in reserve: Jooble may count the day in another time zone or count a request
# that failed on our side, so the local counter stops a little before the real limit
QUOTA_MARGIN = 5

# A new run within this time is skipped: almost no ad can have been published meanwhile
MIN_MINUTES_BETWEEN_RUNS = 60

# HTTP status codes of a key over its quota (429) or rejected (403)
QUOTA_STATUS = (403, 429)

# Local files with the request counter of the day and the time of the last run
QUOTA_FILE = "_quota.json"
RUN_FILE = "_last_run.json"

# Ads per request (``ResultOnPage``; the API default is 30)
PAGE_SIZE = 100

# Most recent ads kept per run
MAX_ADS = 1500

# Region of the searches: the whole Comunidad de Madrid, not only the city
DEFAULT_LOCATION = "Comunidad de Madrid"

# "data scientist" already covers the senior, lead and principal roles and the Spanish title
# "ciberseguridad" finds the same ads as "cybersecurity"
CYBER_QUERY = "ciberseguridad"
DEFAULT_QUERIES: tuple[str, ...] = ("data scientist", CYBER_QUERY)

# Second search: remote jobs in the rest of Spain. Jooble has no remote filter, so the word goes in
# the keywords and most of the ads found are discarded (see ``remote``)
CYBER_REMOTE_QUERIES = ("ciberseguridad remoto", "cybersecurity remote")
# With the pages of each one: 16 requests at most, so that a full run stays within the limit
REMOTE_QUERIES: tuple[tuple[str, int], ...] = (
    ("data scientist remoto", 5),
    ("data scientist remote", 5),
    *((keywords, 3) for keywords in CYBER_REMOTE_QUERIES),
)

# Searches of cybersecurity jobs; every other one is of data jobs. Both also find other jobs
CYBER_SEARCHES = frozenset({CYBER_QUERY, *CYBER_REMOTE_QUERIES})

# Days re-requested before the last run: ``datecreatedfrom`` works by day and an ad can be
# indexed a little after its publication date; the repeated ads are removed by id
OVERLAP_DAYS = 1

TIMEOUT = 60

# Fields kept from each ad, in this order
AD_COLUMNS = [
    "id",
    "updated",
    "title",
    "company",
    "location",
    "salary",
    "type",
    "source",
    "snippet",
    "link",
]

_TAGS = re.compile(r"<[^>]+>")


def _clean(text: str) -> str:
    """Remove the HTML tags and entities of the snippets (e.g. ``<b>`` around the keywords)."""
    return " ".join(html.unescape(_TAGS.sub("", text)).split())


class QuotaExceededError(Exception):
    """The daily request limit was reached (locally counted or answered by the API)."""


@dataclass
class Quota:
    """Local counter of the requests of the day, saved in ``QUOTA_FILE``.

    Attributes:
        path: JSON file of the counter.
        daily_limit: Requests allowed per day (``DAILY_LIMIT - QUOTA_MARGIN``).
        run_limit: Requests allowed in this run.
        today: Day the counter refers to; a new day starts again from zero.
    """

    path: Path
    daily_limit: int = DAILY_LIMIT - QUOTA_MARGIN
    run_limit: int = MAX_DAILY_REQUESTS
    today: date = field(default_factory=date.today)
    run_used: int = 0

    def used(self) -> int:
        """Requests already sent today, by any run."""
        if not self.path.is_file():
            return 0
        data = json.loads(self.path.read_text())
        return int(data["requests"]) if data.get("date") == self.today.isoformat() else 0

    def remaining(self) -> int:
        """Requests this run may still send."""
        return max(0, min(self.daily_limit - self.used(), self.run_limit - self.run_used))

    def spend(self) -> None:
        """Count one request before sending it.

        Raises:
            QuotaExceededError: If the daily or the run limit is reached.
        """
        if self.remaining() == 0:
            raise QuotaExceededError(
                f"{self.used()} requests sent today (limit {self.daily_limit}), "
                f"{self.run_used} in this run (limit {self.run_limit})"
            )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {"date": self.today.isoformat(), "requests": self.used() + 1}
        self.path.write_text(json.dumps(data) + "\n")
        self.run_used += 1


def _post(body: dict[str, Any]) -> dict[str, Any]:
    """Send one search request and return the decoded JSON.

    Args:
        body: JSON body: ``keywords``, ``location``, ``page``...

    Returns:
        The decoded JSON response, with ``totalCount`` and ``jobs``.

    Raises:
        QuotaExceededError: If the API answers that the key is over its limit or rejected.
    """
    host = settings.optional("JOOBLE_HOST", "jooble.org")
    url = f"https://{host}/api/{settings.require('JOOBLE_API_KEY')}"
    response = requests.post(url, json=body, timeout=TIMEOUT)
    if response.status_code in QUOTA_STATUS:
        raise QuotaExceededError(
            f"the API answered {response.status_code}: daily quota reached or key rejected"
        )
    response.raise_for_status()
    result: dict[str, Any] = response.json()
    return result


def parse_ads(jobs: list[dict[str, Any]]) -> pd.DataFrame:
    """Turn the ads of a search response into a typed table.

    Args:
        jobs: The ``jobs`` list of a search response.

    Returns:
        One row per ad with the columns of ``AD_COLUMNS``; empty strings become missing
        values. The columns derived from the text are added at analysis time
        (``enrichment.enrich``), so a change of the dictionaries applies to every saved ad.
    """
    df = pd.DataFrame(jobs).reindex(columns=AD_COLUMNS)
    df["snippet"] = df["snippet"].fillna("").map(_clean)
    df["title"] = df["title"].fillna("").map(_clean)
    df = df.replace("", pd.NA)
    # The id is a signed 64-bit integer; kept as text so no tool rounds it
    df["id"] = df["id"].astype("string")
    # Some ads come with a time zone, or with other decimals, and most without: all of them to UTC
    # without a zone, or they could not be sorted together
    updated = pd.to_datetime(df["updated"], errors="coerce", format="ISO8601", utc=True)
    df["updated"] = updated.dt.tz_localize(None)
    return df


def search(
    keywords: str = "",
    location: str = DEFAULT_LOCATION,
    date_from: date | None = None,
    max_pages: int = 10,
    quota: Quota | None = None,
    company_search: bool = False,
) -> tuple[pd.DataFrame, str | None]:
    """Search the current ads of a location, page by page, stopping safely on errors.

    Args:
        keywords: Keywords; empty for every ad.
        location: Location as written on the Jooble site.
        date_from: Only ads published on or after this day; ``None`` for no limit.
        max_pages: Page limit: one request per page of ``PAGE_SIZE`` ads.
        quota: Request counter checked before each request; ``None`` for no check.
        company_search: The keywords are the exact name of a company.

    Returns:
        The ads found until then (see ``parse_ads``), without duplicates, and the reason
        why the search stopped early (``None`` if it finished).
    """
    body = {"keywords": keywords, "location": location, "ResultOnPage": str(PAGE_SIZE)}
    if date_from is not None:
        body["datecreatedfrom"] = date_from.isoformat()
    if company_search:
        body["companysearch"] = "true"
    frames = []
    stopped = None
    for page in range(1, max_pages + 1):
        try:
            if quota is not None:
                quota.spend()
            data = _post({**body, "page": str(page)})
        except QuotaExceededError as error:
            stopped = f"quota: {error}"
            break
        except requests.RequestException as error:
            # Network errors or a server failure: keep what was downloaded
            stopped = f"request failed: {error}"
            break
        jobs = data.get("jobs", [])
        logger.info(
            "%r page %d: %d ads (total %s)", keywords, page, len(jobs), data.get("totalCount")
        )
        if jobs:
            frames.append(parse_ads(jobs))
        # A short page is the last one: saves the request that would come back empty
        if len(jobs) < PAGE_SIZE:
            break
    if stopped:
        logger.warning("Search %r stopped early, %s", keywords, stopped)
    ads = pd.concat(frames, ignore_index=True).drop_duplicates("id") if frames else parse_ads([])
    return ads, stopped


def _last_run(folder: Path) -> datetime | None:
    """Time of the last run that reached the API, or ``None``."""
    path = folder / RUN_FILE
    if not path.is_file():
        return None
    return datetime.fromisoformat(json.loads(path.read_text())["last_run"])


def _date_from(saved: pd.DataFrame, location: str, keywords: str) -> date | None:
    """First day to search: just before the last ads saved there of that field, or no limit."""
    if saved.empty:
        return None
    same_field = saved["query_keywords"].isin(CYBER_SEARCHES) == (keywords in CYBER_SEARCHES)
    dates = saved.loc[(saved["query_location"] == location) & same_field, "date"]
    return None if dates.empty else dates.max().date() - timedelta(days=OVERLAP_DAYS)


def collect_daily(
    location: str = DEFAULT_LOCATION,
    queries: tuple[str, ...] = DEFAULT_QUERIES,
    max_ads: int = MAX_ADS,
    full: bool = False,
    force: bool = False,
    include_remote: bool = True,
    day: date | None = None,
    folder: Path | None = None,
    now: datetime | None = None,
    quota: Quota | None = None,
) -> Path | None:
    """Save the most recent new ads in the snapshot of the day (incremental download).

    Asks only for the ads published since the day of the last saved snapshot (minus
    ``OVERLAP_DAYS``), drops the ads already saved in any snapshot and keeps the ``max_ads``
    most recent of each field (data and cybersecurity). Running it twice the same day adds the new ads to that day's snapshot.

    Then it searches the whole of Spain (``REMOTE_QUERIES``) and adds only the ads from outside
    Madrid that can be done remotely; ``query_location`` tells them apart.

    Safety checks, each one with a message in the terminal instead of an error:

    - A run less than ``MIN_MINUTES_BETWEEN_RUNS`` after the previous one is skipped.
    - The requests of the day are counted locally (``Quota``): the run stops before the
      daily limit, and also if the API answers that the quota is used up.
    - A network error stops the run; whatever was downloaded until then is saved.

    Args:
        location: Location as written on the Jooble site.
        queries: Keyword searches to run.
        max_ads: Most recent new ads kept of each field.
        full: Ignore the previous snapshots' dates and search every published ad.
        force: Run even if the previous run was moments ago.
        include_remote: Also search the remote jobs of the rest of Spain.
        day: Date of the snapshot (default: today).
        folder: Root folder of the data (default: ``data/raw/jooble``); the snapshots go in
            its ``ads`` subfolder.
        now: Time of the run (default: now).
        quota: Request counter, to share the limit of the run with other searches (default:
            one of its own).

    Returns:
        Path of the snapshot of the day, or ``None`` if nothing was saved.

    Raises:
        ValueError: If the run could exceed ``MAX_DAILY_REQUESTS``.
    """
    pages = math.ceil(max_ads / PAGE_SIZE)
    remote_requests = sum(n for _, n in REMOTE_QUERIES) if include_remote else 0
    if len(queries) * pages + remote_requests > MAX_DAILY_REQUESTS:
        raise ValueError(
            f"{len(queries)} queries x {pages} pages + {remote_requests} of the remote search "
            f"exceeds {MAX_DAILY_REQUESTS} requests"
        )
    folder = folder or source_dir(SOURCE)
    day = day or date.today()
    now = now or datetime.now()

    last_run = _last_run(folder)
    if last_run is not None and not force:
        minutes = (now - last_run).total_seconds() / 60
        if minutes < MIN_MINUTES_BETWEEN_RUNS:
            logger.warning(
                "Jooble skipped: last run %d minutes ago, wait %d minutes or use --force",
                minutes,
                MIN_MINUTES_BETWEEN_RUNS,
            )
            return None
    quota = quota or Quota(folder / QUOTA_FILE, today=day)
    if quota.remaining() == 0:
        logger.warning(
            "Jooble skipped: %d of %d requests already used today; try again tomorrow",
            quota.used(),
            quota.daily_limit,
        )
        return None

    snapshots = folder / "ads"
    saved = load_snapshots(snapshots)
    seen: set[str] = set(saved["id"]) if not saved.empty else set()
    logger.info("%d ads already saved", len(seen))

    searches = [(keywords, location, pages) for keywords in queries]
    if include_remote:
        # After Madrid, so that it is the one left out if the quota runs out
        searches += [(keywords, remote.SPAIN, n) for keywords, n in REMOTE_QUERIES]
    frames = []
    problems = []
    for keywords, place, max_pages in searches:
        date_from = None if full else _date_from(saved, place, keywords)
        logger.info("Searching %r in %s from %s", keywords, place, date_from or "the start")
        ads, stopped = search(keywords, place, date_from, max_pages, quota)
        ads["query_keywords"] = keywords
        ads["query_location"] = place
        frames.append(remote.add_area(ads).drop(columns="area") if place == remote.SPAIN else ads)
        if stopped:
            problems.append(stopped)
            break
    if quota.run_used > 0:
        (folder / RUN_FILE).write_text(json.dumps({"last_run": now.isoformat()}) + "\n")
    logger.info("Requests: %d in this run, %d today", quota.run_used, quota.used())

    # An ad found by several queries is kept once, with the first query that found it
    found = drop_paid_by_hour(pd.concat(frames, ignore_index=True).drop_duplicates("id"))
    new = found[~found["id"].isin(seen)]
    new = new.sort_values("updated", ascending=False, na_position="last")
    from_spain = new["query_location"] == remote.SPAIN
    cyber = new["query_keywords"].isin(CYBER_SEARCHES)
    in_madrid = [new[~from_spain & part].head(max_ads) for part in (~cyber, cyber)]
    new = pd.concat([*in_madrid, new[from_spain]])
    logger.info(
        "%d ads found, %d new (%d remote from outside Madrid)",
        len(found), len(new), int(from_spain.sum()),
    )  # fmt: skip
    if problems:
        logger.warning("Jooble run incomplete (%s); the next run will catch up", problems[0])
    if new.empty:
        logger.info("No new ads to save")
        return None

    path = snapshot_path(snapshots, day)
    if path.is_file():
        new = pd.concat([pd.read_parquet(path), new], ignore_index=True)
    return save_table(new.reset_index(drop=True), path)
