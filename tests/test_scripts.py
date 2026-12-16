from pathlib import Path

import pandas as pd
import pytest

from job_vacancies import __version__, scripts
from job_vacancies.history import UpdateResult


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        scripts.main(["--version"])
    assert __version__ in capsys.readouterr().out


@pytest.fixture
def no_side_effects(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record the dashboards built instead of writing them; dashboards folder in tmp."""
    from job_vacancies.visualization import dashboards, favorites_page

    built: list[str] = []
    monkeypatch.setattr(scripts, "ensure_data_dirs", lambda: None)
    monkeypatch.setattr(scripts, "DASHBOARDS_DIR", tmp_path)
    monkeypatch.setattr(scripts, "_exchange_rates", lambda: None)
    monkeypatch.setattr(dashboards, "build_history", lambda: built.append("history"))
    monkeypatch.setattr(dashboards, "build_jooble", lambda: built.append("jooble"))
    monkeypatch.setattr(favorites_page, "build", lambda: None)
    monkeypatch.setattr(scripts, "_collect_favorites", lambda **kwargs: None)
    return built


def test_history_rebuilds_only_on_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_side_effects: list[str]
) -> None:
    from job_vacancies import history

    results = [UpdateResult("indeed", "skipped", "up to date")]
    monkeypatch.setattr(history, "update_all", lambda force=False: results)
    (tmp_path / "historico_vacantes.html").write_text("old")
    scripts.main(["history"])
    assert no_side_effects == []
    results.append(UpdateResult("ine", "updated", "new quarter"))
    scripts.main(["history"])
    assert no_side_effects == ["history"]


def test_history_all_failed(monkeypatch: pytest.MonkeyPatch, no_side_effects: list[str]) -> None:
    from job_vacancies import history

    monkeypatch.setattr(
        history, "update_all", lambda force=False: [UpdateResult("indeed", "failed", "offline")]
    )
    with pytest.raises(SystemExit, match="network"):
        scripts.main(["history"])


def test_daily_missing_key(monkeypatch: pytest.MonkeyPatch, no_side_effects: list[str]) -> None:
    from job_vacancies.sources import jooble

    def missing(**kwargs: object) -> None:
        raise RuntimeError("Missing setting JOOBLE_API_KEY")

    monkeypatch.setattr(jooble, "collect_daily", missing)
    with pytest.raises(SystemExit, match="JOOBLE_API_KEY"):
        scripts.main(["daily"])
    assert no_side_effects == []


def test_daily_updates_companies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_side_effects: list[str]
) -> None:
    from job_vacancies.sources import jooble

    calls: list[bool] = []
    monkeypatch.setattr(jooble, "collect_daily", lambda **kwargs: tmp_path / "snapshot.parquet")
    monkeypatch.setattr(
        scripts, "_companies", lambda force, build=True: calls.append(force or build)
    )
    scripts.main(["daily"])
    assert calls == [False]
    assert no_side_effects == ["jooble"]
    # Nothing new: the dashboard is rebuilt anyway, without touching the companies
    monkeypatch.setattr(jooble, "collect_daily", lambda **kwargs: None)
    scripts.main(["daily"])
    assert calls == [False]
    assert no_side_effects == ["jooble", "jooble"]


def test_skills_commands(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    no_side_effects: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    from job_vacancies import skills

    path = tmp_path / "skills.csv"
    path.write_text("skill,synonyms,family\npython,,Lenguajes\n")
    monkeypatch.setattr(skills, "SKILLS_FILE", path)
    ads = pd.DataFrame({"title": ["Cyber risk"], "snippet": [""], "salary": [""], "company": ["A"]})
    monkeypatch.setattr(scripts, "_saved_ads", lambda: ads)
    scripts.main(["skills", "add", "Ciberseguridad", "--family", "Dominio", "--synonyms", "cyber"])
    assert "Found in 1 of 1 ads" in capsys.readouterr().out
    assert no_side_effects == ["jooble"]
    # Already there: rebuilt anyway, in case the file was edited by hand
    scripts.main(["skills", "add", "Ciberseguridad", "--family", "Dominio"])
    assert "already exists" in capsys.readouterr().out
    assert no_side_effects == ["jooble", "jooble"]
    scripts.main(["skills", "list"])
    lines = capsys.readouterr().out.splitlines()
    assert [line.split()[0] for line in lines] == ["SKILL", "Ciberseguridad", "python"]
    with pytest.raises(SystemExit, match="Unknown family"):
        scripts.main(["skills", "add", "dax", "--family", "X"])


def test_sectors_commands(
    monkeypatch: pytest.MonkeyPatch,
    no_side_effects: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    from job_vacancies import companies

    row = {**dict.fromkeys(companies.COLUMNS, ""), "company": "Ebury", "aliases": "Ebury"}
    monkeypatch.setattr(companies, "load", lambda: pd.DataFrame([row]))
    monkeypatch.setattr(companies, "apply_user_keywords", lambda: ["Ebury"])
    monkeypatch.setattr(scripts, "_saved_ads", lambda: pd.DataFrame({"company": ["Ebury"]}))
    scripts.main(["sectors", "suggest"])
    assert "Ebury" in capsys.readouterr().out
    scripts.main(["sectors", "add", "ebury", "--sector", "Banca y finanzas"])
    assert no_side_effects == ["jooble"]
    monkeypatch.setattr(companies, "apply_user_keywords", lambda: [])
    scripts.main(["sectors", "add", "ebury", "--sector", "Banca y finanzas"])
    assert no_side_effects == ["jooble", "jooble"]
    scripts.main(["sectors", "list"])
    assert "ebury" in capsys.readouterr().out
