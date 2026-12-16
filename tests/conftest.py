from pathlib import Path

import pytest
import requests

from job_vacancies import favorites, sector_keywords


@pytest.fixture(autouse=True)
def own_sector_keywords(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Keep the keywords that the user adds to the repository out of the tests."""
    path = tmp_path / "sector_keywords.csv"
    monkeypatch.setattr(sector_keywords, "SECTOR_KEYWORDS_FILE", path)
    return path


@pytest.fixture(autouse=True)
def own_favorites(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Never read or write the favorite companies of the user in the tests."""
    path = tmp_path / "favorite_companies.csv"
    monkeypatch.setattr(favorites, "FAVORITES_FILE", path)
    return path


@pytest.fixture(autouse=True)
def no_network(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail instead of downloading: a forgotten stub would spend the real Jooble quota."""
    if "slow" in request.keywords:
        return

    def _blocked(*args: object, **kwargs: object) -> None:
        raise AssertionError("A test tried to use the network")

    monkeypatch.setattr(requests.Session, "request", _blocked)
