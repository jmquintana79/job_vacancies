from datetime import date, datetime
from pathlib import Path

import pandas as pd
import pytest
import requests

from job_vacancies import freshness, history


@pytest.fixture
def source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    """A fake quarterly source writing into tmp_path; ``dates`` drives what it downloads."""
    calls: dict[str, object] = {"n": 0, "dates": ["2026-01-01", "2026-04-01"], "fail": False}
    monkeypatch.setattr(history, "source_dir", lambda name: tmp_path)

    def update() -> None:
        calls["n"] = int(str(calls["n"])) + 1
        if calls["fail"]:
            raise requests.ConnectionError("offline")
        dates = pd.to_datetime(pd.Series(calls["dates"]))
        pd.DataFrame({"date": dates}).to_parquet(tmp_path / "file.parquet")

    calls["source"] = history.HistorySource("fake", "quarterly", update, "file.parquet")
    return calls


def _update(source: dict[str, object], day: date, force: bool = False) -> history.UpdateResult:
    src = source["source"]
    assert isinstance(src, history.HistorySource)
    return history.update_source(src, force=force, today=day)


def test_update_flow(source: dict[str, object], tmp_path: Path) -> None:
    # First run: no data, downloads
    assert _update(source, date(2026, 12, 14)).status == "updated"
    assert source["n"] == 1
    # Q3 cannot be out yet in November: skipped without downloading
    assert _update(source, date(2026, 11, 20)).status == "skipped"
    assert source["n"] == 1
    # Forced: downloads, but nothing new
    assert _update(source, date(2026, 11, 20), force=True).status == "unchanged"
    # A new quarter appears
    source["dates"] = ["2026-01-01", "2026-04-01", "2026-07-01"]
    freshness.save_state(tmp_path, freshness.SourceState(datetime(2026, 12, 1), date(2026, 4, 1)))
    assert _update(source, date(2026, 12, 14)).status == "updated"
    assert freshness.load_state(tmp_path).last_period == date(2026, 7, 1)


def test_network_error_keeps_data(source: dict[str, object], tmp_path: Path) -> None:
    assert _update(source, date(2026, 12, 14)).status == "updated"
    source["fail"] = True
    result = _update(source, date(2026, 12, 14), force=True)
    assert result.status == "failed"
    assert (tmp_path / "file.parquet").is_file()
