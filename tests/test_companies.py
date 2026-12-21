from datetime import date
from pathlib import Path

import pandas as pd
import pytest
import requests

from job_vacancies import companies
from job_vacancies.companies import NOT_CLASSIFIED, RECRUITER, WikidataResult


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("Johnson & Johnson España, S.L.", "johnson & johnson"),
        ("Banco Santander SA", "banco santander"),
        ("Indra Group", "indra"),
        ("Grupo Digital", "grupo digital"),
        ("Accenture Iberia S.L.U.", "accenture"),
        ("El Corte Inglés", "el corte ingles"),
        ("2164 Airbus Defence and Space SAU", "airbus defence and space"),
    ],
)
def test_normalize_company(name: str, key: str) -> None:
    assert companies.normalize_company(name) == key


@pytest.mark.parametrize(
    ("text", "sector"),
    [
        ("pharmaceutical industry", "Salud y farma"),
        ("insurance", "Seguros"),
        ("hospitality industry", "Turismo y hostelería"),
        ("Hospital La Paz", "Salud y farma"),
        ("financial services", "Banca y finanzas"),
        ("Banco Santander", "Banca y finanzas"),
        ("IT consulting", "Consultoría y servicios IT"),
        ("software industry", "Tecnología y software"),
        ("staffing agency", RECRUITER),
        ("Iberdrola Energía", "Energía y utilities"),
        ("aerospace industry", "Defensa y aeroespacial"),
        ("Airbus Defence and Space", "Defensa y aeroespacial"),
        ("automotive industry", "Industria y automoción"),
        ("agriculture", companies.SUSTAINABILITY),
        ("Acme Medio Ambiente", companies.SUSTAINABILITY),
        ("Acme Climatización", None),
        ("security industry", "Seguridad"),
        ("Cash-in-transit", "Seguridad"),
        ("Empresa de Seguridad", "Seguridad"),
        ("Línea Directa Aseguradora", "Seguros"),
        ("cybersecurity industry", "Ciberseguridad"),
        ("computer security", "Ciberseguridad"),
        ("Acme Ciberseguridad", "Ciberseguridad"),
        ("Acme Security", "Ciberseguridad"),
        ("Seguridad Informática Acme", "Ciberseguridad"),
        ("private security", "Seguridad"),
        ("Acme Securities", None),
        ("Seguridad Social", None),
        ("Farmacovigilancia Acme", "Salud y farma"),
        ("Acme", None),
    ],
)
def test_sector_from_text(text: str, sector: str | None) -> None:
    assert companies.sector_from_text(text) == sector


def test_recruiters() -> None:
    assert companies.is_recruiter("michael page")
    assert companies.is_recruiter("hays")
    assert not companies.is_recruiter("haystack")


class FakeWikidata:
    """Batch lookup that records the names asked for."""

    def __init__(self, found: dict[str, tuple[str, list[str]]]) -> None:
        self.found = found
        self.calls: list[list[str]] = []

    def __call__(self, names: list[str]) -> WikidataResult:
        self.calls.append(list(names))
        return WikidataResult({n: self.found[n] for n in names if n in self.found}, set())


def _update(
    path: Path, names: list[object], lookup: FakeWikidata, force: bool = False
) -> pd.DataFrame:
    return companies.update(names, path=path, force=force, lookup=lookup, today=date(2026, 12, 14))


def test_update_unifies_and_classifies(tmp_path: Path) -> None:
    path = tmp_path / "companies.csv"
    lookup = FakeWikidata({"TomTom": ("Q1", ["consumer electronics industry"])})
    names: list[object] = [
        "TomTom", "TomTom", "Johnson & Johnson España", "Johnson & Johnson España, S.L.",
        "Hays", "Banco Sabadell", "Acme", None, "",
    ]  # fmt: skip
    table = _update(path, names, lookup).set_index("company")
    assert len(table) == 5
    assert table.loc["Johnson & Johnson España", "aliases"].count("|") == 1
    assert table.loc["TomTom", ["sector", "source", "wikidata_id"]].tolist() == [
        "Tecnología y software", "wikidata", "Q1",
    ]  # fmt: skip
    assert table.loc["Hays", "sector"] == RECRUITER
    assert table.loc["Banco Sabadell", ["sector", "source"]].tolist() == [
        "Banca y finanzas", "keywords",
    ]  # fmt: skip
    assert table.loc["Acme", "sector"] == NOT_CLASSIFIED
    # Recruiters are not searched in Wikidata
    assert "Hays" not in lookup.calls[0]


def test_update_only_new_and_keeps_manual(tmp_path: Path) -> None:
    path = tmp_path / "companies.csv"
    lookup = FakeWikidata({})
    _update(path, ["Acme", "Beta Seguros"], lookup)
    table = companies.load(path)
    table.loc[table["company"] == "Acme", ["sector", "source"]] = ["Retail y consumo", "manual"]
    companies.save(table, path)

    _update(path, ["Acme", "Beta Seguros", "Gamma"], lookup)
    assert lookup.calls[-1] == ["Gamma"]
    _update(path, [], lookup, force=True)
    assert sorted(lookup.calls[-1]) == ["Beta Seguros", "Gamma"]
    table = companies.load(path).set_index("company")
    assert table.loc["Acme", "sector"] == "Retail y consumo"
    assert table.loc["Beta Seguros", "sector"] == "Seguros"


def test_failed_retry_keeps_wikidata_match(tmp_path: Path) -> None:
    path = tmp_path / "companies.csv"
    _update(path, ["Acme"], FakeWikidata({"Acme": ("Q9", ["insurance"])}))

    def offline(names: list[str]) -> WikidataResult:
        return WikidataResult({}, set(names))

    companies.update([], path=path, force=True, lookup=offline)
    assert companies.load(path).loc[0, "sector"] == "Seguros"


def test_wikidata_lookup_network_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(params: dict[str, str]) -> dict[str, object]:
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(companies, "_wikidata", fail)
    result = companies.wikidata_lookup(["Acme", "Beta"])
    assert result.found == {}
    assert result.not_queried == {"Acme", "Beta"}


def test_wikidata_lookup_needs_same_name_and_industry(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake(params: dict[str, str]) -> dict[str, object]:
        if params["action"] == "wbsearchentities":
            return {
                "search": [
                    {"id": "Q2", "label": "Acme Rockets", "match": {"text": "Acme Rockets"}},
                    {"id": "Q3", "label": "Acme", "match": {"text": "Acme Inc."}},
                ]
            }
        if params["props"] == "claims":
            industry = {"mainsnak": {"datavalue": {"value": {"id": "Q10"}}}}
            return {"entities": {"Q3": {"claims": {"P452": [industry]}}}}
        return {"entities": {"Q10": {"labels": {"en": {"value": "insurance"}}}}}

    monkeypatch.setattr(companies, "_wikidata", fake)
    result = companies.wikidata_lookup(["Acme"])
    assert result.found == {"Acme": ("Q3", ["insurance"])}


def test_add_sector() -> None:
    table = pd.DataFrame(
        [["Acme", "acme", "Acme | ACME S.L.", "Seguros", "keywords", "", "", "2026-12-14"]],
        columns=companies.COLUMNS,
    )
    ads = pd.DataFrame({"company": ["ACME S.L.", "Other", None]})
    out = companies.add_sector(ads, table)
    assert out["company"].tolist()[:2] == ["Acme", "Other"]
    assert out["sector"].tolist() == ["Seguros", NOT_CLASSIFIED, NOT_CLASSIFIED]


def test_sector_from_industries_priority() -> None:
    assert companies.sector_from_industries(["financial services", "insurance"]) == "Seguros"
    assert companies.sector_from_industries(["advertising industry"]) == "Medios y entretenimiento"
    assert companies.sector_from_industries(["conglomerate"]) == "Otros"


def test_sector_from_industries_votes() -> None:
    labels = ["financial services", "other monetary intermediation", "except insurance"]
    assert companies.sector_from_industries(labels) == "Banca y finanzas"
    assert companies.sector_from_industries(["aircraft catering"]) == "Turismo y hostelería"
