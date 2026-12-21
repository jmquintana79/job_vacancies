from pathlib import Path

import pandas as pd

from job_vacancies import ai_training, companies


def test_flag_depends_on_the_company(tmp_path: Path) -> None:
    path = tmp_path / "ai.csv"
    path.write_text("company\nAlignerr\n", "utf-8")
    ads = pd.DataFrame({"company": ["Alignerr", "ACME", None]})
    flagged = ai_training.add_flag(ads, ai_training.load(path))
    assert flagged["ai_training"].tolist() == [True, False, False]
    assert ai_training.load(tmp_path / "missing.csv") == set()


def test_versioned_names_are_canonical() -> None:
    # A name that is only an alias would never match an ad
    assert ai_training.load() <= set(companies.load()["company"])
