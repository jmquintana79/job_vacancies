from datetime import date, datetime, time
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
import requests

from job_vacancies.sources import jooble


def _ad(ad_id: int, updated: str = "2026-12-14T00:00:00.0000000") -> dict[str, Any]:
    return {
        "title": "<b>Senior Data</b> Scientist",
        "location": "Madrid",
        "snippet": "&nbsp;...equipo de <b>datos</b>",
        "salary": "",
        "source": "example.com",
        "type": "Completa",
        "link": "https://jooble.org/jdp/1",
        "company": "ACME",
        "updated": updated,
        "id": ad_id,
    }


def test_parse_ads() -> None:
    df = jooble.parse_ads([_ad(-5630772074997265853)])
    assert list(df.columns) == jooble.AD_COLUMNS
    row = df.iloc[0]
    assert row["id"] == "-5630772074997265853"
    assert row["title"] == "Senior Data Scientist"
    assert row["snippet"] == "...equipo de datos"
    assert pd.isna(row["salary"])
    assert row["updated"] == pd.Timestamp("2026-12-14")


def test_parse_ads_with_and_without_time_zone() -> None:
    dates = ["2026-12-14T00:00:00.0000000", "2026-11-05T08:07:29.0309814+00:00", None, "?"]
    df = jooble.parse_ads([{**_ad(i), "updated": value} for i, value in enumerate(dates)])
    assert df["updated"].dt.tz is None
    assert df["updated"].dt.date.tolist()[:2] == [date(2026, 12, 14), date(2026, 11, 5)]
    assert df["updated"].isna().tolist() == [False, False, True, True]


class FakeApi:
    """Answer the search requests from a fixed list of ads, paged like the real API."""

    def __init__(self, ads: list[dict[str, Any]]) -> None:
        self.ads = ads
        self.bodies: list[dict[str, Any]] = []

    def __call__(self, body: dict[str, Any]) -> dict[str, Any]:
        self.bodies.append(body)
        ads = self.ads
        if "datecreatedfrom" in body:
            ads = [ad for ad in ads if ad["updated"][:10] >= body["datecreatedfrom"]]
        size = int(body["ResultOnPage"])
        start = (int(body["page"]) - 1) * size
        return {"totalCount": len(ads), "jobs": ads[start : start + size]}


def _run(api: FakeApi, folder: Path, day: date, hour: int = 9, **kwargs: Any) -> Path | None:
    """Run collect_daily with the fake API at a given time of the day."""
    kwargs = {"include_remote": False, "queries": ("data scientist",), **kwargs}
    return jooble.collect_daily(
        day=day, folder=folder, now=datetime.combine(day, time(hour)), **kwargs
    )


def test_collect_daily_incremental(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    old = [_ad(i, "2026-12-10T00:00:00") for i in range(150)]
    api = FakeApi(old)
    monkeypatch.setattr(jooble, "_post", api)

    # First run: no previous snapshots, so no date filter; 2 pages (100 + 50 ads)
    first = _run(api, tmp_path, date(2026, 12, 10))
    assert first is not None
    assert [b["page"] for b in api.bodies] == ["1", "2"]
    assert "datecreatedfrom" not in api.bodies[0]
    assert len(pd.read_parquet(first)) == 150

    # Second run: only ads since the day before the last snapshot, and only the new ones saved
    api.ads = old + [_ad(1000 + i, "2026-12-12T00:00:00") for i in range(5)]
    api.bodies.clear()
    second = _run(api, tmp_path, date(2026, 12, 12))
    assert second is not None
    assert api.bodies[0]["datecreatedfrom"] == "2026-12-09"
    assert pd.read_parquet(second)["id"].tolist() == [str(1000 + i) for i in range(5)]

    # Same day, hours later: new ads are appended to that day's snapshot
    api.ads.append(_ad(2000, "2026-12-12T10:00:00"))
    third = _run(api, tmp_path, date(2026, 12, 12), hour=15)
    assert third == second
    assert len(pd.read_parquet(second)) == 6

    # Nothing new: no file written
    assert _run(api, tmp_path, date(2026, 12, 12), hour=18) is None


def test_collect_daily_keeps_most_recent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ads = [_ad(i, f"2026-12-{1 + i % 9:02d}T00:00:00") for i in range(30)]
    api = FakeApi(ads)
    monkeypatch.setattr(jooble, "_post", api)
    path = _run(api, tmp_path, date(2026, 12, 14), max_ads=5)
    assert path is not None
    df = pd.read_parquet(path)
    assert len(df) == 5
    # Days 9 (3 ads) and 8 (3 ads) are the most recent: newest first
    assert df["updated"].dt.day.tolist() == [9, 9, 9, 8, 8]


def test_skips_recent_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    api = FakeApi([_ad(1)])
    monkeypatch.setattr(jooble, "_post", api)
    day = date(2026, 12, 14)
    assert _run(api, tmp_path, day, hour=9) is not None
    calls = len(api.bodies)
    # 30 minutes later: skipped without calling the API
    later = datetime.combine(day, time(9, 30))
    assert jooble.collect_daily(day=day, folder=tmp_path, now=later) is None
    assert len(api.bodies) == calls
    # Unless forced
    api.ads.append(_ad(2))
    assert jooble.collect_daily(day=day, folder=tmp_path, now=later, force=True) is not None


def test_daily_quota(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # 250 ads = 3 pages, but only 2 requests left today: the 2 pages are saved
    api = FakeApi([_ad(i) for i in range(250)])
    monkeypatch.setattr(jooble, "_post", api)
    day = date(2026, 12, 14)
    limit = jooble.DAILY_LIMIT - jooble.QUOTA_MARGIN
    (tmp_path / jooble.QUOTA_FILE).write_text(f'{{"date": "{day}", "requests": {limit - 2}}}')
    path = _run(api, tmp_path, day)
    assert path is not None
    assert len(api.bodies) == 2
    assert len(pd.read_parquet(path)) == 200
    # Quota used up: the next run does not call the API at all
    assert _run(api, tmp_path, day, hour=15) is None
    assert len(api.bodies) == 2
    # A new day starts from zero
    assert jooble.Quota(tmp_path / jooble.QUOTA_FILE, today=date(2026, 12, 15)).used() == 0


def test_api_quota_and_network_errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    api = FakeApi([_ad(i) for i in range(150)])

    def fail_on_page_two(body: dict[str, Any]) -> dict[str, Any]:
        if body["page"] == "2":
            raise jooble.QuotaExceededError("the API answered 429")
        return api(body)

    monkeypatch.setattr(jooble, "_post", fail_on_page_two)
    path = _run(api, tmp_path, date(2026, 12, 14))
    assert path is not None
    assert len(pd.read_parquet(path)) == 100

    def offline(body: dict[str, Any]) -> dict[str, Any]:
        raise requests.ConnectionError("no network")

    monkeypatch.setattr(jooble, "_post", offline)
    assert _run(api, tmp_path, date(2026, 12, 15)) is None


def test_collect_daily_request_budget() -> None:
    with pytest.raises(ValueError, match="exceeds"):
        jooble.collect_daily(queries=("a", "b", "c", "d"), max_ads=1500)


def test_missing_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JOOBLE_API_KEY", raising=False)
    monkeypatch.setattr(jooble.settings, "get", lambda verbose=False: {})
    with pytest.raises(RuntimeError, match="JOOBLE_API_KEY"):
        jooble.search()


def test_collect_daily_adds_remote_ads_of_spain(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    remote_ad = {**_ad(2), "location": "España", "snippet": "Puesto 100% remoto"}
    office_ad = {**_ad(3), "location": "Barcelona", "snippet": "En nuestra oficina"}
    madrid = FakeApi([_ad(1)])
    spain = FakeApi([_ad(1), remote_ad, office_ad])

    def post(body: dict[str, Any]) -> dict[str, Any]:
        return (spain if body["location"] == "España" else madrid)(body)

    monkeypatch.setattr(jooble, "_post", post)
    day = date(2026, 12, 14)
    path = _run(madrid, tmp_path, day)  # as before this search existed
    assert path is not None
    path = _run(madrid, tmp_path, day, hour=12, include_remote=True)
    assert path is not None
    saved = pd.read_parquet(path).set_index("id")["query_location"].to_dict()
    assert saved == {"1": "Comunidad de Madrid", "2": "España"}
    # The first search of Spain has no date limit, although there are ads of Madrid saved
    assert len(spain.bodies) == len(jooble.REMOTE_QUERIES)
    assert "datecreatedfrom" not in spain.bodies[0]
    assert "datecreatedfrom" in madrid.bodies[-1]


def test_collect_daily_drops_jobs_paid_by_hour(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ads = [{**_ad(1), "salary": "11 €/hora"}, {**_ad(2), "salary": "40000 €/año"}, _ad(3)]
    monkeypatch.setattr(jooble, "_post", FakeApi(ads))
    path = _run(FakeApi([]), tmp_path, date(2026, 12, 14))
    assert path is not None
    assert sorted(pd.read_parquet(path)["id"]) == ["2", "3"]


def test_each_field_has_its_own_start_and_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = FakeApi([_ad(i, "2026-12-10T00:00:00") for i in range(5)])
    cyber = FakeApi([_ad(100 + i, "2026-12-01T00:00:00") for i in range(5)])

    def post(body: dict[str, Any]) -> dict[str, Any]:
        return (cyber if body["keywords"] == jooble.CYBER_QUERY else data)(body)

    monkeypatch.setattr(jooble, "_post", post)
    both = jooble.DEFAULT_QUERIES
    _run(data, tmp_path, date(2026, 12, 10))
    # The first search of cybersecurity has no date limit, although there are ads of data saved
    path = _run(data, tmp_path, date(2026, 12, 12), max_ads=3, queries=both)
    assert path is not None
    assert "datecreatedfrom" in data.bodies[-1]
    assert "datecreatedfrom" not in cyber.bodies[0]
    assert len(pd.read_parquet(path)) == 3
    _run(data, tmp_path, date(2026, 12, 14), queries=both)
    assert cyber.bodies[-1]["datecreatedfrom"] == "2026-12-11"


def test_a_full_run_fits_in_the_limit() -> None:
    madrid = len(jooble.DEFAULT_QUERIES) * jooble.MAX_ADS // jooble.PAGE_SIZE
    assert madrid + sum(n for _, n in jooble.REMOTE_QUERIES) <= jooble.MAX_DAILY_REQUESTS
