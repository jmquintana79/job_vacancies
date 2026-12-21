import re
from datetime import date
from pathlib import Path

import pandas as pd

from job_vacancies import analysis
from job_vacancies.visualization import dashboards


def _indeed() -> pd.DataFrame:
    dates = pd.date_range("2023-01-01", "2025-03-31", freq="D")
    frames = [
        pd.DataFrame(
            {
                "date": dates,
                "country": "ES",
                "variable": variable,
                "index_sa": 100.0 + dates.month,
                "index_nsa": 100.0 + dates.month,
            }
        )
        for variable in ("total postings", "new postings")
    ]
    return pd.concat(frames, ignore_index=True)


def _quarters(n: int = 12) -> pd.DatetimeIndex:
    return pd.date_range("2022-01-01", periods=n, freq="QS")


def _eurostat() -> pd.DataFrame:
    rows = []
    for code in ["B-S", *analysis.NACE_SECTIONS]:
        for indicator in ("JOBVAC", "JVR"):
            for i, ts in enumerate(_quarters()):
                rows.append(
                    {
                        "indic_em": indicator,
                        "s_adj": "NSA",
                        "sizeclas": "TOTAL",
                        "nace_r2": code,
                        "date": ts,
                        "value": 100.0 + i + ts.quarter,
                    }
                )
    return pd.DataFrame(rows)


def _ine(label: str, names: list[str]) -> pd.DataFrame:
    rows = [
        {
            "date": ts,
            "year": ts.year,
            "quarter": ts.quarter,
            label: name,
            "vacancies": 1000.0 + 10 * i + 50 * ts.quarter,
        }
        for name in names
        for i, ts in enumerate(_quarters())
    ]
    return pd.DataFrame(rows)


def _jooble() -> pd.DataFrame:
    titles = ["Senior Data Scientist", "Data Engineer", "Lead Data Scientist"] * 4
    return pd.DataFrame(
        {
            "id": [str(i) for i in range(12)],
            "updated": pd.to_datetime(["2026-12-01", "2026-12-10", "2026-11-20"] * 4),
            "title": titles,
            "company": ["ACME", None, "Initech"] * 4,
            "location": ["Madrid"] * 12,
            "salary": ["de 60000 a 70000 €/año", None, "90000 €/año"] * 4,
            "snippet": ["Python, SQL y machine learning, híbrido", "Spark y AWS", "remoto, LLM"]
            * 4,
            "link": [f"https://example.com/{i}" for i in range(12)],
            "date": pd.to_datetime(["2026-12-14"] * 12),
        }
    )


def test_build_history_dashboard(tmp_path: Path) -> None:
    regions = _ine("region", [analysis.INE_TOTAL, analysis.INE_MADRID, "Cataluña"])
    sectors = _ine("sector", analysis.INE_FOCUS)
    path = dashboards.build_history_dashboard(
        _indeed(), _eurostat(), regions, sectors, tmp_path / "h.html", today=date(2026, 12, 14)
    )
    page = path.read_text(encoding="utf-8")
    assert page.startswith("<!DOCTYPE html>")
    assert "Generado el 14-12-2026" in page
    # plotly.js embedded once, so the page works offline
    assert page.count("plotly.js v") <= 2
    assert "Jooble" in page and "Senior Data Scientist" not in page


def test_build_jooble_dashboard(tmp_path: Path) -> None:
    page = dashboards.build_jooble_dashboard(_jooble(), tmp_path / "j.html").read_text("utf-8")
    assert "Senior Data Scientist" in page
    assert "sin clasificar" in page  # no companies table: every sector unclassified
    empty = dashboards.build_jooble_dashboard(pd.DataFrame(), tmp_path / "e.html")
    assert "Todavía no hay ofertas guardadas" in empty.read_text(encoding="utf-8")


def test_jooble_dashboard_with_sectors(tmp_path: Path) -> None:
    from job_vacancies import companies

    ads = _jooble()
    path = tmp_path / "companies.csv"
    companies.update(ads["company"], path=path, lookup=None)
    page = dashboards.build_jooble_dashboard(
        ads, tmp_path / "j.html", company_table=companies.load(path)
    ).read_text("utf-8")
    assert "id='datos-sectores'" in page
    assert "<th>Sector</th>" in page
    assert "Sector vs salario" in page
    assert "Ofertas por sector de la empresa" in page
    heads = re.findall(r"<table class='ads'><thead><tr>(.+?)</tr>", page)
    assert heads and all("<th>Tipo de IA</th><th>Camino</th>" in h for h in heads)
    assert heads and all("<th>Sector</th>" in h and "Modalidad" not in h for h in heads)


def test_jooble_dashboard_lists_every_level(tmp_path: Path) -> None:
    ads = _jooble()
    ads.loc[0, "title"] = "Data Scientist"  # no level anywhere
    page = dashboards.build_jooble_dashboard(ads, tmp_path / "j.html").read_text("utf-8")
    lists = page.split("<h2 id='datos-ofertas'>")[1]
    levels = re.findall(r"<summary>(.+?) <span>(\d+) ofertas", lists)
    assert levels == [("Lead / Head / Manager", "4"), ("Senior", "3"), ("Desconocido", "1")]


def test_jooble_tables_have_filter_values(tmp_path: Path) -> None:
    ads = _jooble()
    ads.loc[0, ["snippet", "salary"]] = ["Python y SQL", "45000 €/año"]
    ads.loc[3, "salary"] = "según valía"
    page = dashboards.build_jooble_dashboard(ads, tmp_path / "j.html").read_text("utf-8")
    # Each skill is a value of its own; the salary is filtered by band
    assert "<td data-v='python|sql'>python, sql</td>" in page
    assert "<td data-v='40-50k'>" in page
    assert "<td data-v='sin banda'>según valía</td>" in page
    assert "Seleccionar todo" in page


def test_jooble_remote_ads_only_in_the_lists(tmp_path: Path) -> None:
    ads = _jooble().assign(query_location="Comunidad de Madrid")
    ads.loc[0, ["query_location", "location", "snippet", "company"]] = [
        "España", "Sevilla", "100% remoto", "Lejana SL",
    ]  # fmt: skip
    page = dashboards.build_jooble_dashboard(ads, tmp_path / "j.html").read_text("utf-8")
    assert "<td title='Sevilla'>Remoto España</td>" in page
    assert "11 ofertas de datos guardadas de Madrid" in page
    assert "title='Lejana SL'" not in page  # companies ranking


def test_jooble_salary_in_another_currency(tmp_path: Path) -> None:
    ads = _jooble()
    ads["salary_eur"] = None
    ads.loc[0, ["title", "salary", "salary_eur"]] = [
        "Data Scientist", "93200 £/año", "≈ 112.000 €/año",
    ]  # fmt: skip
    page = dashboards.build_jooble_dashboard(ads, tmp_path / "j.html").read_text("utf-8")
    assert "<td data-v='otra moneda'>≈ 112.000 €/año (93200 £/año)</td>" in page


def test_jooble_junior_ads_are_not_listed(tmp_path: Path) -> None:
    ads = _jooble()
    ads.loc[0, "title"] = "Junior Data Scientist"
    page = dashboards.build_jooble_dashboard(ads, tmp_path / "j.html").read_text("utf-8")
    assert f"<summary>{dashboards.SENIORITY_NAMES['junior']} " not in page
    assert ">Junior Data Scientist</a>" not in page


def _with_cyber() -> pd.DataFrame:
    ads = _jooble()
    ads.loc[0:4, "title"] = [
        "Senior SOC Analyst", "Pentester", "Data Scientist - Cyber Risk", "Arquitecto de obra",
        "Data Analyst",
    ]  # fmt: skip
    ads.loc[0:4, ["company", "snippet"]] = ["Cyber SL", "SIEM y Python"]
    return ads.assign(query_keywords=["ciberseguridad"] * 5 + ["data scientist"] * 7)


def test_areas_are_studied_apart(tmp_path: Path) -> None:
    page = dashboards.build_jooble_dashboard(_with_cyber(), tmp_path / "j.html").read_text("utf-8")
    parts = dict(re.findall(r"<section class='area' id='(\w+)'>(.*?)</section>", page, re.S))
    assert list(parts) == ["datos", "ciber"]
    listed = {
        key: set(re.findall(r"rel='noopener'>(.+?)</a>", part)) for key, part in parts.items()
    }
    assert listed["ciber"] == {"Senior SOC Analyst", "Pentester", "Data Scientist - Cyber Risk"}
    # The job that joins both can be told apart, also with the filter
    assert parts["ciber"].count("<td data-v='data scientist|ciber + datos'>") == 1
    assert "Data Scientist - Cyber Risk" in listed["datos"]
    assert "Data Analyst" in listed["datos"]  # found by the other search
    assert "Pentester" not in parts["datos"]
    # The noise of the search of cybersecurity counts nowhere: 7 of data, 1 of both, 1 analyst
    assert "9 ofertas de datos guardadas de Madrid" in parts["datos"]
    assert "Rol vs salario" in parts["datos"] and "Nivel vs salario" in parts["ciber"]


def test_career_paths_open_the_area_of_data(tmp_path: Path) -> None:
    ads = _jooble()
    ads.loc[[0, 1], "title"] = ["AI Architect", "Head of AI"]
    page = dashboards.build_jooble_dashboard(ads, tmp_path / "j.html").read_text("utf-8")
    data, cyber = page.split("<section class='area' id='ciber'>")
    section = data.split("<h2 id='caminos'>")[1].split("<h2 id=")[0]
    assert "<h2 id='caminos'>" not in cyber
    assert "Arquitecto de IA <span>1 ofertas" in section
    assert "Líder de IA <span>1 ofertas" in section
    # Senior Data Scientist, published several times; the Lead one only asks for generative AI
    assert "Camino vs familias de skills" in section and "Camino vs salario" in section
    assert "Líder de DS <span>1 ofertas" in section
    assert "<b>65.000 €</b> <small>n=1; muestra baja</small>" in section


def test_ads_of_both_areas_close_the_page(tmp_path: Path) -> None:
    ads = _with_cyber()
    ads.loc[0, "title"] = "Junior AI Security Engineer"
    page = dashboards.build_jooble_dashboard(ads, tmp_path / "j.html").read_text("utf-8")
    last = page.split("<h2 id=")[-1]
    assert last.startswith("'ciber-y-datos'")
    assert "</section>" not in last  # out of the areas: always in view
    assert re.findall(r"rel='noopener'>(.+?)</a>", last) == ["Data Scientist - Cyber Risk"]
    assert "<th>Nivel</th>" in last


def test_ai_training_ads_are_tagged_and_can_be_hidden(tmp_path: Path) -> None:
    ads = _jooble().assign(query_location="Comunidad de Madrid")
    ads.loc[0, ["query_location", "location", "snippet", "company"]] = [
        "España", "Sevilla", "100% remoto", "Alignerr",
    ]  # fmt: skip
    page = dashboards.build_jooble_dashboard(ads, tmp_path / "j.html").read_text("utf-8")
    assert page.count("<tr class='ai'>") == 1  # listed, not removed
    assert "<td data-v='Alignerr'>Alignerr <span class='tag'>Entrenar IA</span></td>" in page
    assert page.count("<label class='hide-ai' hidden><input type='checkbox' checked") == 1
    assert "<label class='hide-ai'" not in dashboards.build_jooble_dashboard(
        _jooble(), tmp_path / "k.html"
    ).read_text("utf-8")


def test_area_without_ads(tmp_path: Path) -> None:
    page = dashboards.build_jooble_dashboard(_jooble(), tmp_path / "j.html").read_text("utf-8")
    assert page.count("Todavía no hay ofertas de Madrid de esta área") == 1


def test_industry_table_goes_first(tmp_path: Path) -> None:
    from job_vacancies import companies

    table = pd.DataFrame(
        [["ACME", "acme", "ACME", companies.SUSTAINABILITY, "manual", "", "", ""],
         ["Initech", "initech", "Initech", "Seguros", "manual", "", "", ""]],
        columns=companies.COLUMNS,
    )  # fmt: skip
    path = dashboards.build_jooble_dashboard(_jooble(), tmp_path / "j.html", company_table=table)
    page = path.read_text("utf-8")
    listed = page[page.index("id='datos-ofertas'") :]
    names = re.findall(r"<summary>([^<]+?) <span>", listed)
    assert names[0] == "Industria y medioambiente"
    assert page.count("<summary>Industria y medioambiente") == 1
    first = listed[: listed.index("</details>")]
    assert "ACME" in first and "Initech" not in first
    # Without any of those companies there is no table
    without = dashboards.build_jooble_dashboard(_jooble(), tmp_path / "w.html")
    assert "<summary>Industria y medioambiente" not in without.read_text("utf-8")


def test_skills_with_and_without_management(tmp_path: Path) -> None:
    ads = pd.concat([_jooble()] * 3, ignore_index=True)
    page = dashboards.build_jooble_dashboard(ads, tmp_path / "j.html").read_text("utf-8")
    assert dashboards.SKILLS_BLOCK in page
    # One of every three ads is of level lead
    assert "Con gesti\\u00f3n (n=12)" in page and "Sin gesti\\u00f3n (n=24)" in page
    # With very few of them, the ads are not split
    few = dashboards.build_jooble_dashboard(_jooble(), tmp_path / "f.html").read_text("utf-8")
    assert "Con gesti\\u00f3n (n=" not in few and "Todas: solo 4 con gesti" in few
