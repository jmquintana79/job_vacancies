from pathlib import Path

import pandas as pd
import pytest

from job_vacancies import ads
from job_vacancies.salary_rules import doubtful_salary, paid_by_hour
from job_vacancies.storage import save_table


@pytest.mark.parametrize(
    ("salary", "by_hour"),
    [
        ("9 - 10 €/hora", True),
        ("40 £/hora", True),
        ("40 USD per hour", True),
        ("35 €/día", False),
        ("40000 €/año", False),
        (None, False),
        (float("nan"), False),
    ],
)
def test_paid_by_hour(salary: object, by_hour: bool) -> None:
    assert paid_by_hour(salary) is by_hour


@pytest.mark.parametrize(
    ("salary", "salary_eur", "doubtful"),
    [
        ("35 €/día", None, True),
        ("500 €/día", None, True),
        ("250 €/mensuales", None, True),
        ("11000 €/año", None, True),
        ("420 £/mensuales", "≈ 502 €/mensuales", True),
        ("100 €/semanales", None, True),
        ("420 £/mensuales", None, False),  # no rate yet
        ("700 £/semanales", "≈ 838 €/semanales", False),
        ("1000 €/mensuales", None, False),
        ("de 800 a 1500 €/mensuales", None, False),  # the maximum counts
        ("12000 €/año", None, False),
        ("45.000 €/año", None, False),
        ("30k €/año", None, False),
        ("900 €", None, False),  # no period
        (None, None, False),
        (float("nan"), None, False),
    ],
)
def test_doubtful_salary(salary: object, salary_eur: object, doubtful: bool) -> None:
    assert doubtful_salary(salary, salary_eur) is doubtful


def test_load_applies_the_salary_rules(tmp_path: Path) -> None:
    assert ads.load(tmp_path).empty
    salaries = ["9 €/hora", "35 €/día", "136 €/mensuales", "40000 €/año", None]
    table = pd.DataFrame({"id": ["1", "2", "3", "4", "5"], "salary": salaries, "company": "ACME"})
    path = save_table(table, tmp_path / "ads" / "date=2026-12-15" / "snapshot.parquet")
    loaded = ads.load(tmp_path).set_index("id")["salary"]
    assert loaded.index.tolist() == ["2", "3", "4", "5"]
    assert loaded[loaded.notna()].to_dict() == {"4": "40000 €/año"}
    assert pd.read_parquet(path)["salary"].tolist()[1] == "35 €/día"  # the saved text stays


def test_load_leaves_out_the_excluded_ads(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ads, "EXCLUDED_FILE", tmp_path / "excluded_ads.csv")
    table = pd.DataFrame({"id": ["6522642451673118488", "-2"], "salary": None, "company": "ACME"})
    path = save_table(table, tmp_path / "ads" / "date=2026-12-15" / "snapshot.parquet")
    assert len(ads.load(tmp_path)) == 2  # no file: nothing excluded
    (tmp_path / "excluded_ads.csv").write_text(
        "id,reason,added\n6522642451673118488,x,2026-12-21\n"
    )
    assert ads.load(tmp_path)["id"].tolist() == ["-2"]
    assert len(pd.read_parquet(path)) == 2  # still saved, so it is not downloaded again


def test_load_leaves_out_the_ads_without_company(tmp_path: Path) -> None:
    names = ["ACME", None, " "]
    table = pd.DataFrame({"id": ["a", "b", "c"], "salary": None, "company": names})
    save_table(table, tmp_path / "ads" / "date=2026-12-15" / "snapshot.parquet")
    assert ads.load(tmp_path)["id"].tolist() == ["a"]
