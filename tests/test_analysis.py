import pandas as pd
import pytest

from job_vacancies import analysis


def _quarterly(
    group: str, values: dict[str, list[float]], start: str = "2022-01-01"
) -> pd.DataFrame:
    rows = []
    for name, series in values.items():
        for i, value in enumerate(series):
            ts = pd.Timestamp(start) + pd.DateOffset(months=3 * i)
            rows.append(
                {"date": ts, "year": ts.year, "quarter": ts.quarter, group: name, "value": value}
            )
    return pd.DataFrame(rows)


def test_indeed_annual_and_profile() -> None:
    dates = pd.date_range("2024-01-01", "2025-06-30", freq="D")
    # Twice as many ads in March as in any other month
    nsa = [200.0 if d.month == 3 else 100.0 for d in dates]
    df = pd.DataFrame(
        {"date": dates, "variable": "new postings", "index_sa": 100.0, "index_nsa": nsa}
    )
    annual = analysis.indeed_annual(df, "new postings")
    assert annual["partial"].tolist() == [False, True]
    profile = analysis.indeed_month_profile(df)
    assert profile["year"].unique().tolist() == [2024]  # 2025 is incomplete
    march = profile.loc[profile["month"] == 3, "vs_year"].iloc[0]
    assert march == pytest.approx((200 / (1300 / 12) - 1) * 100)


def test_quarter_profile_and_annual_mean() -> None:
    # Q3 always 50 % above the other quarters; 2024 incomplete
    df = _quarterly("sector", {"J": [100, 100, 150, 100, 100, 100, 150, 100, 100]})
    profile = analysis.quarter_profile(df, "sector", "value")
    assert profile.set_index("quarter")["vs_year"].round(1).to_dict() == {
        1: -11.1,
        2: -11.1,
        3: 33.3,
        4: -11.1,
    }
    annual = analysis.annual_mean(df, "sector", "value")
    assert annual["year"].tolist() == [2022, 2023]
    assert annual["yoy"].iloc[1] == 0


def test_last_year_growth() -> None:
    df = _quarterly("region", {"A": [10] * 4 + [15] * 4, "B": [10] * 4 + [5] * 4})
    growth = analysis.last_year_growth(df, "region", "value")
    assert growth["region"].tolist() == ["B", "A"]
    assert growth["growth"].tolist() == [-50.0, 50.0]
    assert growth.attrs["period"][1] == pd.Timestamp("2023-10-01")


def test_region_share() -> None:
    df = _quarterly("region", {analysis.INE_MADRID: [20] * 4, analysis.INE_TOTAL: [100] * 4})
    share = analysis.region_share(df.rename(columns={"value": "vacancies"}))
    assert share["share"].tolist() == [20.0]


def _ads() -> pd.DataFrame:
    from job_vacancies import enrichment

    return enrichment.enrich(
        pd.DataFrame(
            {
                "title": ["Senior Data Scientist"] * 6 + ["Data Engineer"] * 6,
                "snippet": ["Python y SQL, remoto"] * 6 + ["Spark, híbrido"] * 6,
                "salary": ["50000 €/año"] * 6 + [None] * 6,
            }
        )
    )


def test_skills_by_group() -> None:
    share, per_group, used = analysis.skills_by_group(_ads(), "role")
    assert used == 12
    assert share.loc["data scientist", "python"] == 100
    assert share.loc["data engineer", "python"] == 0
    assert per_group["data engineer"] == 6


def test_salary_by_skill_and_bands() -> None:
    groups, stats, used = analysis.salary_distribution(_ads(), "skills")
    assert used == 6
    assert set(groups["group"]) == {"python", "sql"}
    assert set(stats["median"]) == {50000.0}
    share, used = analysis.band_distribution(
        _ads(), "work_mode", "salary_band", ["40-50k", "50-60k"]
    )
    assert used == 6
    assert share.loc["remoto", "50-60k"] == 100


def test_company_ranking() -> None:
    ads = pd.DataFrame(
        {
            "company": ["b", "B2", "a", "a", "c", "c", None],
            "sector": ["x", "y", "x", "x", "y", "y", "y"],
            "seniority": ["senior", "lead", "principal", "senior", "senior", "senior", "lead"],
            "updated": pd.to_datetime(
                [
                    "2026-12-01",
                    "2026-12-02",
                    "2026-12-03",
                    "2026-12-05",
                    "2026-11-01",
                    "2026-11-02",
                    "2026-12-09",
                ]
            ),
        }
    )
    table = analysis.company_ranking(ads, ["principal", "lead", "senior", "junior"])
    assert list(table["company"]) == ["a", "c", "b", "B2"]
    assert list(table["ads"]) == [2, 2, 1, 1]
    first = table.iloc[0]
    assert (first["principal"], first["senior"], first["junior"]) == (1, 1, 0)
    assert first["sector"] == "x"
    assert first["last"] == pd.Timestamp("2026-12-05")


def test_sector_ranking() -> None:
    ads = pd.DataFrame(
        {
            "company": ["a", "a", "b", "c", "d", None],
            "sector": ["none", "none", "none", "x", "x", "x"],
            "seniority": ["senior", "unknown", "unknown", "senior", "lead", "lead"],
        }
    )
    table = analysis.sector_ranking(ads, ["lead", "senior", "unknown"], last="none")
    assert list(table["sector"]) == ["x", "none"]  # last, although it has more ads
    assert list(table["ads"]) == [2, 3]
    assert list(table["companies"]) == [2, 2]
    assert table.loc[1, ["lead", "senior", "unknown"]].tolist() == [0, 1, 2]


def test_salary_distribution() -> None:
    ads = pd.DataFrame(
        {
            "role": ["a", "a", "a", "b", "c"],
            "salary_min": [30e3, 40e3, 50e3, 50e3, None],
            "salary_max": [50e3, 40e3, 90e3, 70e3, None],
        }
    )
    ads["salary_annual"] = (ads["salary_min"] + ads["salary_max"]) / 2
    groups, stats, used = analysis.salary_distribution(ads, "role", ["a", "b", "c", "d"])
    assert used == 4
    assert groups["group"].tolist() == ["b", "a", "c", "d"]  # without salaries, last
    assert groups["n"].tolist() == [1, 3, 0, 0]
    # One salary is not a distribution: no statistics for "b"
    assert stats["group"].unique().tolist() == ["a"]
    top = stats.set_index("measure").loc["salary_max"]
    assert top[["low", "q1", "median", "q3", "high"]].tolist() == [40e3, 45e3, 50e3, 70e3, 90e3]
    by_max, _, _ = analysis.salary_distribution(ads, "role", ["a", "b"], sort_by="salary_max")
    assert by_max["group"].tolist() == ["b", "a"]


def test_with_management_and_share_by_flag() -> None:
    ads = pd.DataFrame(
        {
            "skills": [["python", "roadmap"], ["python"], ["sql", "sql"], []],
            "seniority": ["senior", "lead", "sin dato", "sin dato"],
        }
    )
    flag = analysis.with_management(ads, {"roadmap"})
    assert flag.tolist() == [True, True, False, False]
    table, yes, no = analysis.share_by_flag(ads["skills"], flag)
    assert (yes, no) == (2, 2)
    assert table.index.tolist() == ["python", "roadmap", "sql"]
    assert table["yes"].tolist() == [100, 50, 0]
    # A repeated value counts once, and the ad without any counts in the total
    assert table["no"].tolist() == [0, 0, 50]
    assert analysis.share_by_flag(ads["skills"], flag, top=1)[0].index.tolist() == ["python"]
    # A group without ads has no shares, not an error
    assert analysis.share_by_flag(ads["skills"], flag & False)[0]["yes"].tolist() == [0, 0, 0]
