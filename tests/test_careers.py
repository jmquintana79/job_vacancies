import pandas as pd
import pytest

from job_vacancies import careers, enrichment
from job_vacancies.enrichment import AI_CLASSIC, AI_GENERATIVE, AI_HYBRID, AI_UNCLEAR, NOT_STATED

AI = "ML/AI engineer"
DS = "data scientist"


@pytest.mark.parametrize(
    ("title", "role", "level", "kind", "path"),
    [
        ("Arquitecto/a de IA", AI, NOT_STATED, AI_UNCLEAR, "arquitecto"),
        ("Lead AI Deployment Architect", AI, "lead", AI_CLASSIC, "arquitecto"),
        ("Principal AI Platform Engineer", AI, "principal", AI_HYBRID, "arquitecto"),
        ("Junior AI Architect", AI, "junior", AI_UNCLEAR, ""),
        ("Head of AI", AI, "lead", AI_UNCLEAR, "lider-ia"),
        ("Coordinador/a experto IA", AI, "senior", AI_UNCLEAR, "lider-ia"),
        ("Manager Machine Learning Operations", AI, "lead", AI_CLASSIC, "lider-ml"),
        ("Staff Machine Learning Engineer", AI, "principal", AI_CLASSIC, "lider-ml"),
        ("Senior Data Scientist", DS, "senior", AI_HYBRID, "lider-ml"),
        ("Senior Data Scientist", DS, "senior", AI_UNCLEAR, ""),
        ("Data Scientist", DS, NOT_STATED, AI_CLASSIC, ""),
        # The few leads of data science count although they do not say the kind of AI
        ("Manager Data Scientist", DS, "lead", AI_UNCLEAR, "lider-ml"),
        ("Principal Data Scientist, GenAI", DS, "principal", AI_GENERATIVE, ""),
        ("Staff AI Engineer", AI, "principal", AI_UNCLEAR, ""),
        ("Lead Data Analyst", "data analyst", "lead", AI_CLASSIC, ""),
    ],
)
def test_path_of(title: str, role: str, level: str, kind: str, path: str) -> None:
    assert careers.path_of(title, role, level, kind) == path


def _ads(rows: list[tuple[str, str | None, str, str, str | None]]) -> pd.DataFrame:
    ads = pd.DataFrame(rows, columns=["title", "company", "updated", "snippet", "salary"])
    ads = ads.assign(
        id=[str(i) for i in range(len(ads))],
        updated=pd.to_datetime(ads["updated"]),
        area="Madrid",
        ai_training=False,
    )
    return enrichment.enrich(ads)


def test_copies_of_an_ad_are_one_vacancy_with_all_they_say() -> None:
    ads = _ads(
        [
            ("Senior Data Scientist", "ACME", "2026-12-01", "Machine learning", "60000 €/año"),
            ("SENIOR data scientist", "ACME", "2026-12-10", "Agentes y LLM", None),
            ("Senior Data Scientist", None, "2026-12-05", "Machine learning", None),
            ("Senior Data Scientist", None, "2026-12-04", "Machine learning", None),
        ]
    )
    found = careers.vacancies(ads)
    assert len(found) == 3  # those without a company may be different
    joined = found.iloc[0]
    assert joined["updated"] == pd.Timestamp("2026-12-10")
    assert joined["ai_kind"] == AI_HYBRID
    assert joined["salary_annual"] == 60000
    assert {"machine learning", "LLM"} <= set(joined["skills"])


def test_the_copy_of_madrid_wins_and_ai_training_is_left_out() -> None:
    ads = _ads(
        [
            ("AI Architect", "ACME", "2026-12-10", "LLM", None),
            ("AI Architect", "ACME", "2026-12-01", "LLM", None),
            ("AI Architect", "Trainer", "2026-12-01", "LLM", None),
        ]
    )
    ads["area"] = ["Remoto España", "Madrid", "Madrid"]
    ads["ai_training"] = [False, False, True]
    found = careers.vacancies(ads)
    assert found[["company", "area", "ai_kind"]].to_numpy().tolist() == [
        ["ACME", "Madrid", AI_GENERATIVE]
    ]
    assert careers.vacancies(ads[ads["ai_training"]]).empty


def test_every_copy_has_the_path_of_its_vacancy() -> None:
    ads = _ads(
        [
            ("Senior Data Scientist", "ACME", "2026-12-01", "Machine learning", None),
            ("Senior Data Scientist", "ACME", "2026-12-10", "Buscamos talento", None),
            ("Data Analyst", "ACME", "2026-12-10", "SQL", None),
            ("AI Architect", "Trainer", "2026-12-10", "", None),
        ]
    )
    ads["ai_training"] = [False, False, False, True]
    found = careers.add_path(ads)
    assert found["career"].tolist() == ["Líder de DS", "Líder de DS", "Sin camino", "Sin camino"]
    assert found.index.equals(ads.index)
    assert careers.add_path(ads.drop(columns="ai_training"))["career"].iloc[3] == "Arquitecto de IA"
    assert careers.add_path(ads.iloc[:0]).empty
