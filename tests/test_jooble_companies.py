from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from job_vacancies import ads as saved_ads
from job_vacancies.sources import jooble, jooble_companies


class FakeApi:
    """Ads by exact company name, as ``companysearch`` does."""

    def __init__(self, ads: dict[str, list[int]]) -> None:
        self.ads = ads
        self.bodies: list[dict[str, Any]] = []

    def __call__(self, body: dict[str, Any]) -> dict[str, Any]:
        self.bodies.append(body)
        assert body["companysearch"] == "true"
        size = int(body["ResultOnPage"])
        start = (int(body["page"]) - 1) * size
        jobs = [
            {"id": i, "title": "Job", "company": body["keywords"], "updated": "2026-12-14"}
            for i in self.ads.get(body["keywords"], [])
        ]
        return {"totalCount": len(jobs), "jobs": jobs[start : start + size]}

    def searched(self) -> list[str]:
        names = [body["keywords"] for body in self.bodies]
        self.bodies.clear()
        return names


def _at(day: int, hour: int = 9) -> datetime:
    return datetime(2026, 12, day, hour)


def test_collect_is_incremental(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    api = FakeApi({"ACME": [1, 2], "Initech": [3]})
    monkeypatch.setattr(jooble, "_post", api)
    names = ["ACME", "acme sa", "Initech"]
    assert jooble_companies.collect(names, folder=tmp_path, now=_at(16)) is not None
    assert all("datecreatedfrom" not in body for body in api.bodies)
    assert api.searched() == names
    # Moments later nothing is asked; the next day, only the names that have ads
    jooble_companies.collect(names, folder=tmp_path, now=_at(16))
    assert api.searched() == []
    api.ads["ACME"].append(4)
    jooble_companies.collect(names, folder=tmp_path, now=_at(17))
    assert {body["datecreatedfrom"] for body in api.bodies} == {"2026-12-15"}
    assert api.searched() == ["ACME", "Initech"]
    jooble_companies.collect(names, folder=tmp_path, now=_at(25))
    assert "acme sa" in api.searched()
    saved = saved_ads.load(tmp_path, saved_ads.COMPANY_ADS)
    assert sorted(saved["id"]) == ["1", "2", "3", "4"]
    assert jooble_companies.load_state(tmp_path)["acme"]["first"].startswith("2026-12-16")
    # They never reach the analysis of the market
    assert saved_ads.load(tmp_path).empty


def test_collect_goes_on_after_the_quota(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    api = FakeApi({"ACME": list(range(150)), "Initech": [900], "Umbrella": [901]})
    monkeypatch.setattr(jooble, "_post", api)
    names = ["ACME", "Initech", "Umbrella"]
    quota = jooble.Quota(tmp_path / jooble.QUOTA_FILE, run_limit=3, today=_at(16).date())
    jooble_companies.collect(names, quota=quota, folder=tmp_path, now=_at(16))
    assert api.searched() == ["ACME", "ACME", "Initech"]
    jooble_companies.collect(names, folder=tmp_path, now=_at(16, 12))
    assert api.searched()[0] == "Umbrella"


def test_incomplete_search_is_repeated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(jooble, "_post", FakeApi({"ACME": list(range(150))}))
    quota = jooble.Quota(tmp_path / jooble.QUOTA_FILE, run_limit=1, today=_at(16).date())
    jooble_companies.collect(["ACME"], quota=quota, folder=tmp_path, now=_at(16))
    assert len(saved_ads.load(tmp_path, saved_ads.COMPANY_ADS)) == 100
    assert jooble_companies.load_state(tmp_path) == {}
