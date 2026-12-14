from pathlib import Path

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
    from job_vacancies.visualization import dashboards

    built: list[str] = []
    monkeypatch.setattr(scripts, "ensure_data_dirs", lambda: None)
    monkeypatch.setattr(scripts, "DASHBOARDS_DIR", tmp_path)
    monkeypatch.setattr(dashboards, "build_history", lambda: built.append("history"))
    monkeypatch.setattr(dashboards, "build_jooble", lambda: built.append("jooble"))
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
