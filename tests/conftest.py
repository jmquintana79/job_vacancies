from pathlib import Path

import pytest

from job_vacancies import sector_keywords


@pytest.fixture(autouse=True)
def own_sector_keywords(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Keep the keywords that the user adds to the repository out of the tests."""
    path = tmp_path / "sector_keywords.csv"
    monkeypatch.setattr(sector_keywords, "SECTOR_KEYWORDS_FILE", path)
    return path
