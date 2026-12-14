from pathlib import Path

import pytest

from job_vacancies import settings


@pytest.fixture
def credentials(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / ".credentials"
    path.write_text("# comment\nSECRET_KEY=from-file\nEMPTY=\n")
    monkeypatch.setattr(settings, "CREDENTIALS_FILE", path)
    monkeypatch.delenv("SECRET_KEY", raising=False)
    return path


def test_require_reads_file(credentials: Path) -> None:
    assert settings.require("SECRET_KEY") == "from-file"


def test_environment_wins(credentials: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SECRET_KEY", "from-env")
    assert settings.require("SECRET_KEY") == "from-env"


def test_require_empty_fails(credentials: Path) -> None:
    with pytest.raises(RuntimeError, match="EMPTY"):
        settings.require("EMPTY")


def test_optional_default(credentials: Path) -> None:
    assert settings.optional("MISSING", "default") == "default"


def test_missing_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "CREDENTIALS_FILE", tmp_path / "none")
    assert settings.get() == {}
