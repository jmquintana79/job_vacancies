from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from job_vacancies import analysis, enrichment, remote
from job_vacancies.visualization import favorites_page as page

TODAY = date(2027, 3, 10)


def _ads(rows: list[tuple[str, str, str | None]], **columns: object) -> pd.DataFrame:
    """Ads from (company, title, publication date)."""
    df = pd.DataFrame(rows, columns=["company", "title", "updated"])
    return df.assign(
        id=[str(i) for i in range(len(df))],
        updated=pd.to_datetime(df["updated"]),
        location="Madrid",
        salary=None,
        snippet="",
        link="https://example.com/",
        date=pd.Timestamp("2026-12-16"),
        query_location="Comunidad de Madrid",
    ).assign(**columns)


def test_unique_vacancies() -> None:
    ads = _ads(
        [
            ("ACME", "Data Analyst", "2026-12-10"),
            ("ACME", "DATA ANALYST", "2026-12-01"),
            ("ACME", "Data Analyst", None),
            ("ACME", "Data Analyst", "2027-03-05"),
            ("Initech", "Data Analyst", "2026-12-10"),
            ("ACME", "Driver", None),
            ("ACME", "Driver", None),
        ],
        salary=["30000 €/año", None, None, None, None, None, None],
    )
    found = analysis.unique_vacancies(ads)
    dates = found[["company", "title", "updated"]].astype(str).fillna("NaT").to_numpy().tolist()
    assert dates == [
        ["ACME", "DATA ANALYST", "2026-12-01"],
        ["Initech", "Data Analyst", "2026-12-10"],
        ["ACME", "Data Analyst", "2027-03-05"],
        ["ACME", "Driver", "NaT"],
    ]
    assert found.loc[0, "salary"] == "30000 €/año"  # taken from the copy


def test_periods_tell_the_complete_ones() -> None:
    ads = _ads(
        [
            ("ACME", "a", "2025-11-01"),  # before the year of the first download: left out
            ("ACME", "b", "2026-10-01"),
            ("ACME", "c", "2027-01-05"),
            ("ACME", "d", "2027-01-06"),
            ("ACME", "e", "2027-03-01"),
        ]
    )
    followed = {"ACME": date(2026, 12, 16), "Initech": date(2027, 2, 1)}
    months = analysis.vacancies_by_period(ads, followed, TODAY, "M")
    rows = [tuple(row) for row in months.itertuples(index=False)]
    assert rows == [
        ("ACME", 2026, 10, 1, False),
        ("ACME", 2027, 1, 2, True),
        ("ACME", 2027, 2, 0, True),
        ("ACME", 2027, 3, 1, False),
        ("Initech", 2027, 2, 0, True),
    ]
    table, partial = analysis.company_calendar(
        months, ["ACME", "Initech", "New"], "month", list(range(1, 13))
    )
    assert table.shape == (3, 12)
    assert table.loc["ACME", [1, 2, 10]].tolist() == [2, 0, 1]
    assert partial.loc["ACME"].to_numpy().nonzero()[0].tolist() == [2, 9]
    assert table.loc["New"].isna().all()


def test_month_profile_is_the_mean_of_the_complete_years() -> None:
    ads = _ads([("ACME", str(i), "2027-05-01") for i in range(4)])
    ads = pd.concat([ads, _ads([("ACME", "x", "2028-05-01"), ("ACME", "y", "2028-05-02")])])
    followed = {"ACME": date(2027, 1, 1)}
    months = analysis.vacancies_by_period(ads, followed, date(2028, 12, 1), "M")
    table, partial = analysis.company_calendar(months, ["ACME"], "month", [5])
    assert table.iloc[0, 0] == 3
    assert not partial.iloc[0, 0]


@pytest.mark.parametrize(
    ("title", "snippet", "role"),
    [
        ("Internal Audit Analyst", "", enrichment.OTHER_ROLE),
        ("Internal Audit Analyst", "SQL y Power BI", "data analyst"),
        ("Analyste Qualité Aéronautique", "", enrichment.OTHER_ROLE),
        ("Analista de datos", "", "data analyst"),
        ("Software Architect", "", enrichment.OTHER_ROLE),
        ("Arquitecto de datos", "", "data architect"),
        ("Ingeniero/a Industrial", "", enrichment.OTHER_ROLE),
        ("Ingeniero/a de IA", "", "ML/AI engineer"),
    ],
)
def test_roles_among_every_job(title: str, snippet: str, role: str) -> None:
    ads = enrichment.enrich(_ads([("ACME", title, "2026-12-10")], snippet=snippet))
    assert enrichment.confirm_architects(ads).loc[0, "role"] == role


def test_ads_of_other_companies_are_left_out() -> None:
    own = _ads([("ACME", "Data Analyst", "2026-12-10"), ("ACME", "Driver", "2026-12-10")])
    own["snippet"] = ["Initech is seeking a Data Analyst", "ACME Spain is seeking a driver"]
    found = page.favorite_ads(own, own.iloc[:0], {"ACME": ["ACME"]})
    assert found["title"].tolist() == ["Driver"]
    assert page.favorite_ads(own.iloc[:1], own.iloc[:0], {"ACME": ["ACME"]}).empty


def test_favorite_ads_joins_both_downloads() -> None:
    own = _ads([("ACME", "Driver", "2026-12-10"), ("Other", "Driver", "2026-12-10")])
    daily = _ads(
        [("Acme SA", "Data Scientist remoto", "2026-12-11")],
        id="9", location="Sevilla", query_location=remote.SPAIN,
    )  # fmt: skip
    found = page.favorite_ads(own, daily, {"ACME": ["ACME", "Acme SA"]})
    assert found["company"].tolist() == ["ACME", "ACME"]
    assert found["area"].tolist() == [remote.MADRID, remote.REMOTE]
    assert page.favorite_ads(own, pd.DataFrame(), {}).empty


@pytest.mark.parametrize("size", [1, 2, 20])
def test_page_with_any_number_of_companies(tmp_path: Path, size: int) -> None:
    names = {f"Company {i}": [f"Company {i}"] for i in range(size)}
    rows: list[tuple[str, str, str | None]] = []
    for i, name in enumerate(list(names)[: max(1, size - 1)]):  # the last one has no ads
        rows += [(name, f"Senior Data Scientist {n}", "2027-01-05") for n in range(i + 1)]
    ads = _ads(rows, snippet="Python y SQL, híbrido", salary="50000 €/año")
    path = page.build_page(
        page.favorite_ads(ads, pd.DataFrame(), names),
        names,
        tmp_path / "favorites.html",
        followed=dict.fromkeys(names, date(2026, 12, 16)),
        today=TODAY,
    )
    text = path.read_text("utf-8")
    assert f"Comparación de {size} empresas" in text
    assert all(f"<b>{name}</b></td>" in text for name in names)
    assert text.count("Senior Data Scientist") >= len(rows)


def test_page_without_favorites(tmp_path: Path) -> None:
    path = page.build_page(pd.DataFrame(), {}, tmp_path / "favorites.html", today=TODAY)
    assert "company.favorite" in path.read_text("utf-8")
    path = page.build_page(pd.DataFrame(), {"ACME": ["ACME"]}, path, today=TODAY)
    assert "collect.daily" in path.read_text("utf-8")


def test_roles_and_levels_are_shares_of_the_target_vacancies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    used: dict[str, pd.DataFrame] = {}
    original = analysis.share_by_company

    def _record(
        ads: pd.DataFrame, names: list[str], column: str, values: list[str]
    ) -> tuple[pd.DataFrame, pd.DataFrame]:
        share, counts = original(ads, names, column, values)
        used.setdefault(column, share.copy())  # the chart renames the rows of the one it gets
        return share, counts

    monkeypatch.setattr(analysis, "share_by_company", _record)
    rows: list[tuple[str, str, str | None]] = [
        ("ACME", "Senior Data Scientist", "2027-01-05"),
        ("ACME", "Data Analyst", "2027-01-05"),
        ("ACME", "Data Engineer", "2027-01-05"),
        *[("ACME", f"Senior Driver {i}", "2027-01-05") for i in range(20)],
    ]
    names = {"ACME": ["ACME"]}
    ads = page.favorite_ads(_ads(rows), pd.DataFrame(), names)
    page.build_page(ads, names, tmp_path / "favorites.html", today=TODAY)
    assert used["role"].loc["ACME"].to_dict() == {
        "data scientist": 50,
        "ML/AI engineer": 0,
        "data analyst": 50,
    }
    assert used["seniority"].loc["ACME", ["senior", enrichment.NOT_STATED]].tolist() == [50, 50]


def test_page_separates_the_areas(tmp_path: Path) -> None:
    rows: list[tuple[str, str, str | None]] = [
        ("ACME", "Data Analyst", "2027-01-05"),
        ("ACME", "Pentester", "2027-01-05"),
        ("ACME", "AI Security Engineer", "2027-01-05"),
        ("ACME", "Driver", "2027-01-05"),
    ]
    names = {"ACME": ["ACME"]}
    ads = page.favorite_ads(_ads(rows), pd.DataFrame(), names)
    summary = analysis.company_summary(ads, ["ACME"], TODAY).loc["ACME"]
    assert summary[["ads", "data", "cyber", "both"]].tolist() == [4, 1, 2, 1]
    text = page.build_page(ads, names, tmp_path / "f.html", today=TODAY).read_text("utf-8")
    assert "Ciberseguridad <span>2 ofertas" in text
    assert "Ciberseguridad + datos <span>" not in text  # part of cybersecurity, with a tag
    assert text.count("<span class='tag'>ciber + datos</span>") == 1
    assert "<th>Camino</th>" in text and "<td>Sin camino</td>" in text
