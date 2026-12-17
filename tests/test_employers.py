import pytest

from job_vacancies import employers


@pytest.mark.parametrize(
    ("snippet", "name"),
    [
        ("Initech is seeking a Data Analyst", "Initech"),
        ("...Initech SA in Getafe, Madrid, is looking for an engineer", "Initech SA"),
        ("Initech en Madrid busca un Scrum Master", "Initech"),
        ("A leading company is seeking an engineer", None),
        ("Una empresa de defensa busca un ingeniero", None),
        ("You will work with data", None),
        (None, None),
    ],
)
def test_named_employer(snippet: str | None, name: str | None) -> None:
    found = employers.named_employer(snippet)
    assert found is None if name is None else found is not None and found.startswith(name)


@pytest.mark.parametrize(
    ("snippet", "other"),
    [
        ("Initech is seeking a Data Analyst", True),
        ("ACME Defence SAU is seeking an engineer", False),
        ("AcmeGroup busca un ingeniero", False),
        ("A leading company is seeking an engineer", False),
        ("You will work with data", False),
    ],
)
def test_is_other_company(snippet: str, other: bool) -> None:
    assert employers.is_other_company(snippet, ["ACME", "Acme Group"]) is other
