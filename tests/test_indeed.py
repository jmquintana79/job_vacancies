import pytest

from job_vacancies.sources import indeed

CSV = """date,jobcountry,indeed_job_postings_index_SA,indeed_job_postings_index_NSA,variable
2020-02-02,ES,100.1,100.28,total postings
2020-02-01,ES,100,100,total postings
2020-02-01,ES,100,100,new postings
"""


def test_parse() -> None:
    df = indeed.parse(CSV)
    assert list(df.columns) == ["date", "country", "variable", "index_sa", "index_nsa"]
    total = df[df["variable"] == "total postings"]
    assert total["date"].is_monotonic_increasing
    assert total["index_sa"].tolist() == [100.0, 100.1]


@pytest.mark.slow
def test_download_spain() -> None:
    df = indeed.download("ES")
    assert (df["country"] == "ES").all()
    assert str(df["date"].min().date()) == "2020-02-01"
