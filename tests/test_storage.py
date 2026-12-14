from datetime import date
from pathlib import Path

import pandas as pd

from job_vacancies.storage import load_snapshots, save_table, snapshot_path


def test_snapshots_round_trip(tmp_path: Path) -> None:
    for day, ids in ((date(2026, 12, 1), [1, 2]), (date(2026, 12, 2), [3])):
        save_table(pd.DataFrame({"id": ids}), snapshot_path(tmp_path, day))
    df = load_snapshots(tmp_path)
    assert df["id"].tolist() == [1, 2, 3]
    assert df["date"].dt.day.tolist() == [1, 1, 2]


def test_load_snapshots_empty(tmp_path: Path) -> None:
    assert load_snapshots(tmp_path).empty
