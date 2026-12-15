import pytest

from job_vacancies.text import normalize_text, synonym_pattern, synonyms_regex


@pytest.mark.parametrize(
    ("synonym", "text", "found"),
    [
        ("cyber risk", "Senior Data Scientist - Cyber-Risk Analytics", True),
        ("cyber", "CYBER, threat", True),
        ("cyber", "cybersecurity", False),
        ("Power BI", "PowerBI / power-bi", True),
        ("Ciberseguridad", "ciberseguridád.", True),
        ("ing", "consulting", False),
        ("statistic*", "statistical models", True),
        ("*mysql", "mysql", True),
        ("c", "c++ developer", False),
        ("c++", "experto en C++, linux", True),
        ("java", "programador java+ ingles", True),
        ("java", "javascript", False),
        ("r", "Python, R y SQL", True),
        ("r", "R&D", False),
    ],
)
def test_synonyms(synonym: str, text: str, found: bool) -> None:
    regex = synonyms_regex([synonym])
    assert regex is not None
    assert bool(regex.search(normalize_text(text))) is found


@pytest.mark.parametrize("synonym", ["", " ", "*", "--", "&"])
def test_synonyms_that_would_match_everything(synonym: str) -> None:
    assert synonym_pattern(synonym) == ""
    assert synonyms_regex([synonym]) is None
