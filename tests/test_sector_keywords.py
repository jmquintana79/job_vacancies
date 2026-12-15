from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from job_vacancies import companies, sector_keywords
from job_vacancies.companies import NOT_CLASSIFIED, USER_KEYWORD, USER_SECTORS

BANK = "Banca y finanzas"
TODAY = date(2026, 12, 15)


def test_add(own_sector_keywords: Path) -> None:
    keyword, changed = sector_keywords.add("Ebury", "banca y finanzas", USER_SECTORS)
    assert (keyword.sector, changed) == (BANK, True)
    assert sector_keywords.add("ebury", BANK, USER_SECTORS)[1] is False
    with pytest.raises(ValueError, match="already exists"):
        sector_keywords.add("ebury", "Seguros", USER_SECTORS)
    sector_keywords.add("ebury", "Seguros", USER_SECTORS, force=True)
    assert [k.sector for k in sector_keywords.load()] == ["Seguros"]
    for keyword_text, sector in (("x", NOT_CLASSIFIED), ("x", "Banca"), ("&", BANK)):
        with pytest.raises(ValueError, match="Unknown sector|Not a valid"):
            sector_keywords.add(keyword_text, sector, USER_SECTORS)


def test_longest_keyword_wins(own_sector_keywords: Path) -> None:
    sector_keywords.add("prima", "Seguros", USER_SECTORS)
    sector_keywords.add("prima foods", "Retail y consumo", USER_SECTORS)
    keywords = sector_keywords.load()
    found = sector_keywords.find(["Prima Foods SL"], keywords)
    assert found is not None and found.sector == "Retail y consumo"
    assert sector_keywords.find(["Primavera"], keywords) is None


def test_keywords_win_over_everything_but_manual(tmp_path: Path, own_sector_keywords: Path) -> None:
    path = tmp_path / "companies.csv"
    row = dict.fromkeys(companies.COLUMNS, "")
    rows = [
        {**row, "company": "Ebury", "aliases": "Ebury", "sector": NOT_CLASSIFIED},
        {**row, "company": "Ebury Manual", "aliases": "Ebury Manual", "sector": "Otros",
         "source": "manual"},
        {**row, "company": "Ebury Labs", "aliases": "Ebury Labs", "sector": "Salud y farma",
         "source": "wikidata", "wikidata_id": "Q1", "industries": "pharmaceutical industry"},
    ]  # fmt: skip
    companies.save(pd.DataFrame(rows), path)
    sector_keywords.add("ebury", BANK, USER_SECTORS)
    assert companies.apply_user_keywords(path, TODAY) == ["Ebury", "Ebury Labs"]
    table = companies.load(path).set_index("company")
    assert table["sector"].to_dict() == {"Ebury": BANK, "Ebury Labs": BANK, "Ebury Manual": "Otros"}
    assert table.loc["Ebury", "source"] == USER_KEYWORD

    # Also for the companies that arrive later
    table = companies.update(["Ebury Spain Branch"], path, lookup=None, today=TODAY)
    assert set(table.loc[table["source"] != "manual", "sector"]) == {BANK}

    # Without the keyword the automatic sector comes back
    sector_keywords.save([])
    companies.apply_user_keywords(path, TODAY)
    table = companies.load(path).set_index("company")
    assert table.loc["Ebury", "sector"] == NOT_CLASSIFIED
    assert tuple(table.loc["Ebury Labs", ["sector", "source"]]) == ("Salud y farma", "wikidata")
