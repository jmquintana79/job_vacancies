from pathlib import Path

import pandas as pd
import pytest

from job_vacancies import skills


@pytest.fixture
def path(tmp_path: Path) -> Path:
    file = tmp_path / "skills.csv"
    file.write_text(
        "skill,synonyms,family\npower bi,,BI\nIA,ai | inteligencia artificial,ML / IA\n"
    )
    return file


def test_versioned_dictionary_is_valid() -> None:
    dictionary = skills.load()
    names = [s.name for s in dictionary]
    assert len(names) == len(set(names))
    assert {s.family for s in dictionary} <= set(skills.FAMILIES)
    for text in ("cyber risk analytics", "cybersecurity", "ciberdefensa", "ciberriesgo"):
        assert "Ciberseguridad" in skills.find(text, dictionary)


def test_add_new_skill(path: Path) -> None:
    skill, changed = skills.add("Ciberseguridad", "dominio", ["cyber", " ", "Cyber"], path=path)
    assert changed
    assert (skill.family, skill.synonyms) == ("Dominio", ("cyber",))
    assert skills.find("cyber risk", skills.load(path)) == ["Ciberseguridad"]


def test_add_to_existing_skill(path: Path) -> None:
    skill, changed = skills.add("ia", "ML / IA", ["AI", "artificial intelligence"], path=path)
    assert changed
    assert skill.name == "IA"
    assert skill.synonyms == ("ai", "inteligencia artificial", "artificial intelligence")
    assert skills.add("IA", "ML / IA", ["ai"], path=path)[1] is False
    assert len(skills.load(path)) == 2


@pytest.mark.parametrize(
    ("name", "family", "synonyms", "message"),
    [
        ("*", "BI", [], "Not a valid"),
        ("a | b", "BI", [], "Not a valid"),
        ("dax", "BI", ["--"], "Not a valid"),
        ("dax", "Otra", [], "Unknown family"),
        ("PowerBI", "BI", [], "already found by the skill power bi"),
    ],
)
def test_add_rejects(path: Path, name: str, family: str, synonyms: list[str], message: str) -> None:
    before = path.read_text()
    with pytest.raises(ValueError, match=message):
        skills.add(name, family, synonyms, path=path)
    assert path.read_text() == before


def test_suggest(path: Path) -> None:
    ads = pd.DataFrame(
        {
            "title": ["Analyst Power BI"] * 4 + ["Supply chain analyst"] * 4 + ["Pricing"] * 4,
            "snippet": ["Estamos buscando data governance"] * 4 + [None] * 8,
            "company": ["A", "B", "C", "D"] * 2 + ["A"] * 4,
        }
    )
    # Neither the known skill, the usual wording nor the phrases of a single company
    assert skills.suggest(ads, skills.load(path))["phrase"].tolist() == [
        "data governance",
        "supply chain",
    ]
