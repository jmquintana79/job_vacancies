from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from job_vacancies import companies, favorites, scripts
from job_vacancies.visualization import favorites_page


def _table() -> pd.DataFrame:
    rows = [
        ("Iberix Sistemas", "iberix sistemas", "Iberix Sistemas", "Defensa y aeroespacial"),
        ("Iberix", "iberix", "Iberix | IBERIX S.A.", "Defensa y aeroespacial"),
        ("Telefónica", "telefonica", "Telefónica", "Telecomunicaciones"),
        ("Michael Page", "michael page", "Michael Page", companies.RECRUITER),
        ("ING", "ing", "ING", "Banca y finanzas"),
        ("Acme Consulting", "acme consulting", "Acme Consulting", "sin clasificar"),
    ]
    table = pd.DataFrame(rows, columns=["company", "key", "aliases", "sector"])
    return table.assign(**dict.fromkeys(set(companies.COLUMNS) - set(table.columns), ""))


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("IBERIX", ["Iberix Sistemas", "Iberix"]),
        ("telefonica", ["Telefónica"]),
        ("ing", ["ING"]),  # not "Consulting"
        ("consul", ["Acme Consulting"]),  # no whole word: part of the name
        ("nobody", []),
        ("  ", []),
    ],
)
def test_search(text: str, names: list[str]) -> None:
    assert favorites.search(_table(), text)["company"].tolist() == names


def test_mark_and_unmark(own_favorites: Path) -> None:
    table = _table()
    favorites.mark(favorites.search(table, "telefonica"), today=date(2026, 12, 16))
    favorites.mark(favorites.search(table, "telefonica"), today=date(2026, 12, 17))
    favorites.mark(favorites.search(table, "iberix").iloc[[1]])
    assert favorites.load()["company"].tolist() == ["Iberix", "Telefónica"]
    assert favorites.load().set_index("company").loc["Telefónica", "added"] == "2026-12-16"
    marked = favorites.add_favorite(table)
    assert marked.loc[marked["favorite"], "company"].tolist() == ["Iberix", "Telefónica"]
    favorites.unmark(favorites.search(table, "telefonica"))
    assert favorites.load()["company"].tolist() == ["Iberix"]
    with pytest.raises(ValueError, match="Michael Page"):
        favorites.mark(favorites.search(table, "michael"))


def test_favorites_survive_the_companies_table(tmp_path: Path) -> None:
    path = tmp_path / "companies.csv"
    companies.update(["Telefónica S.A.", "Acme"], path=path, lookup=None)
    favorites.mark(favorites.search(companies.load(path), "telefonica"))
    # Classified again with a new alias, and then made again from scratch under another name
    companies.update(["TELEFONICA"], path=path, lookup=None, force=True)
    for _ in range(2):
        table = favorites.add_favorite(companies.load(path))
        assert table["favorite"].sum() == 1
        path.unlink()
        companies.update(["Acme", "TELEFONICA"], path=path, lookup=None)
    # The table itself is public: it must not say which ones are favorites
    assert "favorite" not in path.read_text("utf-8")


@pytest.fixture
def cli(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Commands over the table of the tests; returns the downloads and pages made."""
    built: list[str] = []
    ads = pd.DataFrame({"company": ["IBERIX S.A.", "Iberix", "ING"]})
    monkeypatch.setattr(scripts, "ensure_data_dirs", lambda: None)
    monkeypatch.setattr(scripts, "_saved_ads", lambda: ads)
    monkeypatch.setattr(companies, "load", _table)
    monkeypatch.setattr(scripts, "_exchange_rates", lambda: None)
    monkeypatch.setattr(
        scripts, "_collect_favorites", lambda groups: built.append("+".join(groups))
    )
    monkeypatch.setattr(favorites_page, "build", lambda: built.append("page"))
    return built


def test_company_list(cli: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    scripts.main(["company", "favorite", "telefonica"])
    capsys.readouterr()
    scripts.main(["company", "list"])
    lines = capsys.readouterr().out.splitlines()
    assert [line.split()[0] for line in lines[1:7]] == [
        "Acme", "Iberix", "Iberix", "ING", "Michael", "Telefónica",
    ]  # fmt: skip
    assert lines[2].split()[:2] == ["Iberix", "2"]
    assert lines[6].endswith("yes")
    scripts.main(["company", "list", "--filter", "iberix"])
    assert "2 companies, 0 favorites" in capsys.readouterr().out
    scripts.main(["company", "list", "--favorites"])
    assert "1 companies, 1 favorites" in capsys.readouterr().out
    assert cli == ["Telefónica", "page"]  # listing changes nothing


def test_company_favorite_with_several_matches(
    cli: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    with pytest.raises(SystemExit, match="--all"):
        scripts.main(["company", "favorite", "iberix"])
    assert favorites.load().empty
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    for answer in ("", "7"):
        monkeypatch.setattr("builtins.input", lambda prompt, answer=answer: answer)
        if answer:
            with pytest.raises(SystemExit, match="Not a valid answer"):
                scripts.main(["company", "favorite", "iberix"])
        else:
            scripts.main(["company", "favorite", "iberix"])
        assert favorites.load().empty
    assert cli == []
    monkeypatch.setattr("builtins.input", lambda prompt: "1")
    scripts.main(["company", "favorite", "iberix"])
    assert favorites.load()["company"].tolist() == ["Iberix"]
    scripts.main(["company", "favorite", "iberix", "--all"])
    assert favorites.load()["company"].tolist() == ["Iberix", "Iberix Sistemas"]
    scripts.main(["company", "unfavorite", "iberix", "--all"])
    assert favorites.load().empty
    # Both are the same company; unmarking downloads nothing
    assert cli == ["Iberix", "page", "Iberix", "page", "page"]


def test_company_favorite_refused(cli: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit, match="No company matches"):
        scripts.main(["company", "favorite", "nobody"])
    scripts.main(["company", "favorite", "michael page"])
    assert "is a recruiter" in capsys.readouterr().out
    assert favorites.load().empty


def test_groups_join_the_variants_of_a_name() -> None:
    rows = [
        ("SCH Banco Santander, S.A.", "sch banco santander", "SCH Banco Santander, S.A."),
        ("Santander", "santander", "Santander"),
        ("BBVA", "bbva", "BBVA | Bbva"),
        ("Bilbao Vizcaya SA", "bilbao vizcaya", "Bilbao Vizcaya SA"),
    ]
    table = pd.DataFrame(rows, columns=["company", "key", "aliases"]).assign(sector="")
    favorites.mark(table.iloc[:3])
    favorites.mark(table.iloc[3:], group="BBVA")
    names = favorites.names_by_group(table)
    assert names == {
        "BBVA": ["BBVA", "Bilbao Vizcaya SA", "bilbao vizcaya"],
        "Santander": ["Santander", "SCH Banco Santander, S.A.", "sch banco santander"],
    }
    ads = pd.DataFrame({"company": ["SANTANDER", "bilbao vizcaya sa", "Other", None]})
    found = favorites.add_group(ads, names)
    assert found["company"].tolist() == ["Santander", "BBVA"]
    assert found["published_name"].tolist() == ["SANTANDER", "bilbao vizcaya sa"]
    # Moved to a group of its own afterwards
    favorites.mark(table.iloc[3:], group="Bilbao")
    assert set(favorites.names_by_group(table)) == {"BBVA", "Bilbao", "Santander"}


def test_favorites_file_without_groups(own_favorites: Path) -> None:
    own_favorites.write_text(
        "company,key,added\nBanco Santander,banco santander,2026-12-16\n"
        "Santander,santander,2026-12-16\n"
    )
    assert favorites.load()["group"].tolist() == ["Santander", "Santander"]


def test_company_favorite_with_a_name_not_saved_yet(cli: list[str]) -> None:
    scripts.main(["company", "favorite", "Iberix Holding Nuevo", "--group", "Iberix"])
    assert favorites.names_by_group(_table())["Iberix"][0] == "Iberix Holding Nuevo"
    assert cli == ["Iberix", "page"]
    # It can be unmarked too, although the table of companies does not have it
    scripts.main(["company", "unfavorite", "holding nuevo"])
    assert favorites.load().empty
