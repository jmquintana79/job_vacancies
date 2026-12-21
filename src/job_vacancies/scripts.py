"""Command line entry points.

Examples:

    job-vacancies --version
    job-vacancies init                  # create the data folders
    job-vacancies history               # Indeed, Eurostat and INE if new data is possible,
                                        # then the historical dashboard
    job-vacancies history --force       # download them all anyway
    job-vacancies daily                 # new Jooble ads since the last run, then their dashboard
    job-vacancies companies             # unify the company names and classify the new ones
    job-vacancies companies --force     # classify them all again (except the manual rows)
    job-vacancies dashboards --which jooble
    job-vacancies skills add "Ciberseguridad" --family Dominio --synonyms "cyber, cybersecurity"
    job-vacancies skills list           # also suggest
    job-vacancies sectors add "ebury" --sector "Banca y finanzas"
    job-vacancies sectors list          # also suggest
    job-vacancies indeed                # one source, always downloaded (also eurostat, ine)
"""

import argparse
import logging
import sys
from collections import Counter
from typing import TYPE_CHECKING

from job_vacancies import __version__
from job_vacancies.config import DATA_DIR, DASHBOARDS_DIR, ensure_data_dirs

if TYPE_CHECKING:
    import pandas as pd

    from job_vacancies.sources.jooble import Quota

logger = logging.getLogger(__name__)


def _build_parser() -> argparse.ArgumentParser:
    """Build the command line argument parser."""
    parser = argparse.ArgumentParser(prog="job-vacancies", description="Job vacancies tools.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Create the data folders.")
    for name in ("indeed", "eurostat", "ine"):
        commands.add_parser(name, help=f"Download {name} now, without the freshness checks.")

    history = commands.add_parser(
        "history", help="Update Indeed, Eurostat and INE when new data is possible."
    )
    history.add_argument("--force", action="store_true", help="Skip the freshness checks.")

    daily = commands.add_parser("daily", help="Download the new Jooble ads (incremental).")
    daily.add_argument("--location", default="Comunidad de Madrid", help="Jooble location.")
    daily.add_argument("--queries", nargs="+", default=None, help="Keyword searches.")
    daily.add_argument("--max-ads", type=int, default=1500, help="Most recent ads kept.")
    daily.add_argument(
        "--full", action="store_true", help="Search every ad, not only since the last run."
    )
    daily.add_argument(
        "--force", action="store_true", help="Run even if the last run was moments ago."
    )

    companies = commands.add_parser(
        "companies", help="Unify the company names of the saved ads and classify their sector."
    )
    companies.add_argument(
        "--force", action="store_true", help="Classify every company again, except manual rows."
    )

    skills = commands.add_parser("skills", help="Dictionary of skills (reference/skills.csv).")
    actions = skills.add_subparsers(dest="action", required=True)
    add = actions.add_parser("add", help="Add a skill, or synonyms to an existing one.")
    add.add_argument("name", help="Skill name.")
    add.add_argument("--family", required=True, help="Family of the skill, e.g. Dominio.")
    add.add_argument("--synonyms", default="", help="Other ways to write it, comma separated.")
    add.add_argument("--force", action="store_true", help="Add it even if another skill finds it.")
    actions.add_parser("list", help="List the skills in alphabetical order.")
    suggest = actions.add_parser("suggest", help="Frequent phrases that are not a skill yet.")
    suggest.add_argument("--top", type=int, default=40, help="Phrases and words shown.")
    suggest.add_argument("--min-ads", type=int, default=4, help="Minimum ads with the phrase.")

    sectors = commands.add_parser(
        "sectors", help="Company keywords that give a sector (reference/sector_keywords.csv)."
    )
    actions = sectors.add_subparsers(dest="action", required=True)
    add = actions.add_parser("add", help="Add a keyword of the company name and its sector.")
    add.add_argument("keyword", help="Word or phrase of the company name.")
    add.add_argument("--sector", required=True, help="One of the sectors of the project.")
    add.add_argument("--force", action="store_true", help="Change the sector of a keyword.")
    actions.add_parser("list", help="List the keywords in alphabetical order.")
    suggest = actions.add_parser("suggest", help="Companies without a sector, most ads first.")
    suggest.add_argument("--top", type=int, default=40, help="Companies shown.")

    company = commands.add_parser("company", help="Favorite companies (private, in data/).")
    actions = company.add_subparsers(dest="action", required=True)
    listing = actions.add_parser("list", help="List the companies in alphabetical order.")
    listing.add_argument("--filter", default="", help="Text of the company name.")
    listing.add_argument("--favorites", action="store_true", help="Only the favorites.")
    for action, verb in (("favorite", "Mark"), ("unfavorite", "Unmark")):
        choose = actions.add_parser(action, help=f"{verb} a company as favorite.")
        choose.add_argument("name", help="Company name, or part of it.")
        choose.add_argument("--all", action="store_true", help=f"{verb} every match.")
        if action == "favorite":
            choose.add_argument(
                "--group", default="", help="Company they belong to, if its name is different."
            )

    dashboards = commands.add_parser("dashboards", help="Build the HTML dashboards.")
    dashboards.add_argument(
        "--which", choices=("history", "jooble", "favorites", "all"), default="all"
    )
    return parser


def _history(force: bool) -> None:
    """Update the historical sources and rebuild their dashboard only when needed."""
    from job_vacancies.history import update_all
    from job_vacancies.visualization import dashboards

    results = update_all(force=force)
    for result in results:
        logger.info("[%s] %s: %s", result.status.upper(), result.name, result.message)
    changed = any(result.status == "updated" for result in results)
    dashboard = DASHBOARDS_DIR / f"{dashboards.HISTORY_NAME}.html"
    if changed or not dashboard.is_file():
        dashboards.build_history()
    else:
        logger.info("Historical dashboard unchanged: no source has new data")
    if all(result.status == "failed" for result in results):
        raise SystemExit("Every historical source failed: check the network connection")


def _daily(args: argparse.Namespace) -> None:
    """Download the new Jooble ads and rebuild their dashboard.

    It is rebuilt even without new ads (none published, run skipped or quota used up), so that
    it always shows the current dictionaries and rules.
    """
    from job_vacancies.sources import jooble

    # Shared, so that both downloads together stay within the limit of a run
    quota = _jooble_quota()
    try:
        path = jooble.collect_daily(
            location=args.location,
            queries=tuple(args.queries or jooble.DEFAULT_QUERIES),
            max_ads=args.max_ads,
            full=args.full,
            force=args.force,
            quota=quota,
        )
        _collect_favorites(quota=quota, force=args.force)
    except RuntimeError as error:
        # Missing API key: a clear message instead of a traceback
        raise SystemExit(str(error)) from None
    if path is not None:
        _companies(force=False, build=False)
    _exchange_rates()
    _build_ads_dashboards()


def _jooble_quota() -> "Quota":
    """Request counter of this run."""
    from job_vacancies.config import source_dir
    from job_vacancies.sources import jooble

    return jooble.Quota(source_dir(jooble.SOURCE) / jooble.QUOTA_FILE)


def _collect_favorites(
    quota: "Quota | None" = None, force: bool = False, groups: list[str] | None = None
) -> None:
    """Download the new ads of the favorite companies, or only of some of them."""
    from job_vacancies import companies, favorites
    from job_vacancies.sources import jooble_companies

    names = favorites.names_by_group(companies.load())
    wanted = [name for group, known in names.items() if groups is None or group in groups
              for name in known]  # fmt: skip
    if wanted:
        jooble_companies.collect(wanted, quota=quota or _jooble_quota(), force=force)


def _build_ads_dashboards() -> None:
    """Rebuild the dashboards made from the Jooble ads."""
    from job_vacancies.visualization import dashboards, favorites_page

    dashboards.build_jooble()
    favorites_page.build()


def _exchange_rates() -> None:
    """Save the exchange rate of the ads with a salary in another currency."""
    import pandas as pd
    import requests

    from job_vacancies.sources import ecb

    from job_vacancies import ads as saved

    frames = [saved.load(), saved.load(snapshots=saved.COMPANY_ADS)]
    frames = [frame for frame in frames if not frame.empty]
    if not frames:
        return
    try:
        ecb.update(pd.concat(frames, ignore_index=True).drop_duplicates("id"))
    except (requests.RequestException, KeyError, ValueError) as error:
        # Only a help to read the tables: the next run tries again
        logger.warning("Exchange rates not updated (%s): salaries shown as published", error)


def _companies(force: bool, build: bool = True) -> None:
    """Add the companies of the saved ads to companies.csv and classify the new ones."""
    from job_vacancies import companies

    ads = _saved_ads()
    if ads.empty:
        logger.warning("No Jooble ads saved yet: run invoke collect.daily first")
        return
    try:
        companies.update(ads["company"], force=force)
    except OSError as error:
        # The sector is a bonus: a problem with the CSV must not lose the day's download
        logger.warning("Companies not updated (%s): the dashboard keeps the old sectors", error)
    if build:
        _build_ads_dashboards()


def _saved_ads() -> "pd.DataFrame":
    """Saved Jooble ads (empty before the first download)."""
    from job_vacancies import ads

    return ads.load()


def _print_table(rows: list[tuple[object, ...]], header: tuple[str, ...]) -> None:
    """Print aligned columns."""
    cells = [header, *(tuple(str(value) for value in row) for row in rows)]
    widths = [max(len(row[i]) for row in cells) for i in range(len(header))]
    for row in cells:
        print("  ".join(v.ljust(w) for v, w in zip(row, widths, strict=True)).rstrip())


def _skills(args: argparse.Namespace) -> None:
    """Add, list or suggest skills."""
    from job_vacancies import enrichment, skills
    from job_vacancies.text import normalize_text

    ads = _saved_ads()
    if args.action == "add":
        try:
            skill, changed = skills.add(
                args.name, args.family, args.synonyms.split(","), force=args.force
            )
        except ValueError as error:
            raise SystemExit(str(error)) from None
        synonyms = ", ".join(skill.synonyms) or "none"
        if not changed:
            print(f"{skill.name} ({skill.family}) already exists. Synonyms: {synonyms}")
            # The file may have been edited by hand
            if not ads.empty:
                _build_ads_dashboards()
            return
        print(f"Saved {skill.name} ({skill.family}). Synonyms: {synonyms}")
        if not ads.empty:
            found = enrichment.enrich(ads)
            found = found[found["skills"].map(lambda names: skill.name in names)]
            print(f"Found in {len(found)} of {len(ads)} ads")
            for title in found["title"].head(5):
                print(f"  - {title}")
            _build_ads_dashboards()
    elif args.action == "list":
        counts: Counter[str] = Counter()
        if not ads.empty:
            counts.update(enrichment.enrich(ads)["skills"].explode().dropna())
        rows: list[tuple[object, ...]] = [
            (s.name, s.family, counts.get(s.name, 0), ", ".join(s.synonyms))
            for s in sorted(skills.load(), key=lambda s: normalize_text(s.name))
        ]
        _print_table(rows, ("SKILL", "FAMILY", "ADS", "SYNONYMS"))
    elif ads.empty:
        logger.warning("No Jooble ads saved yet: run invoke collect.daily first")
    else:
        table = skills.suggest(ads, skills.load(), min_ads=args.min_ads)
        single = ~table["phrase"].str.contains(" ")
        for part, header in ((table[~single], "PHRASE"), (table[single], "WORD")):
            _print_table(
                list(part.head(args.top).itertuples(index=False, name=None)),
                (header, "ADS", "COMPANIES", "EXAMPLE"),
            )
            print()


def _sectors(args: argparse.Namespace) -> None:
    """Add, list or suggest company keywords with their sector."""
    from job_vacancies import companies, sector_keywords

    if args.action == "add":
        try:
            keyword, saved = sector_keywords.add(
                args.keyword, args.sector, companies.USER_SECTORS, force=args.force
            )
        except ValueError as error:
            raise SystemExit(str(error)) from None
        print(f"{'Saved' if saved else 'Already exists:'} {keyword.keyword} -> {keyword.sector}")
        # Also when it exists: the file may have been edited by hand
        changed = companies.apply_user_keywords()
        print(f"{len(changed)} companies changed sector")
        for name in changed:
            print(f"  - {name}")
        if not _saved_ads().empty:
            _build_ads_dashboards()
        return
    table = companies.load()
    if args.action == "list":
        keywords = sector_keywords.load()
        rows: list[tuple[object, ...]] = []
        for keyword in keywords:
            names = [
                row["company"]
                for row in table.to_dict("records")
                if sector_keywords.find(
                    [row["company"], *row["aliases"].split(companies.ALIAS_SEP)], [keyword]
                )
            ]
            rows.append((keyword.keyword, keyword.sector, len(names), ", ".join(names[:3])))
        if rows:
            _print_table(rows, ("KEYWORD", "SECTOR", "COMPANIES", "EXAMPLES"))
        else:
            print("No keywords yet. Add one with invoke sectors.add")
        print("\nSectors: " + ", ".join(sorted(companies.USER_SECTORS)))
        return
    ads = _saved_ads()
    if ads.empty:
        logger.warning("No Jooble ads saved yet: run invoke collect.daily first")
        return
    named = companies.add_sector(ads, table)
    pending = named[named["sector"] == companies.NOT_CLASSIFIED]["company"].value_counts()
    print(f"{len(pending)} companies without a sector")
    _print_table([(n, c) for n, c in pending.head(args.top).items()], ("COMPANY", "ADS"))


def _choose(names: list[str]) -> list[int]:
    """Ask which of several companies, by number.

    Returns:
        The chosen positions, from 0; empty if none.

    Raises:
        SystemExit: If nobody can answer (no terminal) or the answer is not valid.
    """
    for number, name in enumerate(names, start=1):
        print(f"  {number}. {name}")
    if not sys.stdin.isatty():
        raise SystemExit("Several companies match: write a longer name or use --all")
    answer = input("Which ones? Numbers separated by commas, 'all', or Enter for none: ").strip()
    if answer.lower() == "all":
        return list(range(len(names)))
    numbers = [part.strip() for part in answer.split(",") if part.strip()]
    if not all(n.isdecimal() and 1 <= int(n) <= len(names) for n in numbers):
        raise SystemExit(f"Not a valid answer: {answer!r}. Nothing changed")
    return sorted({int(n) - 1 for n in numbers})


def _company(args: argparse.Namespace) -> None:
    """List the companies, or mark and unmark the favorites."""
    import pandas as pd

    from job_vacancies import companies, favorites
    from job_vacancies.text import normalize_text
    from job_vacancies.visualization import favorites_page

    table = favorites.add_favorite(favorites.with_saved(companies.load()))
    table = table.sort_values("company", key=lambda names: names.map(normalize_text))
    ads = _saved_ads()
    if args.action == "list":
        if args.filter:
            table = favorites.search(table, args.filter)
        if args.favorites:
            table = table[table["favorite"]]
        counts: dict[object, int] = {}
        if not ads.empty:
            counts = companies.add_sector(ads, table)["company"].value_counts().to_dict()
        rows: list[tuple[object, ...]] = [
            (r["company"], counts.get(r["company"], 0), r["sector"], "yes" if r["favorite"] else "")
            for r in table.to_dict("records")
        ]
        _print_table(rows, ("COMPANY", "ADS", "SECTOR", "FAVORITE"))
        print(f"\n{len(rows)} companies, {int(table['favorite'].sum())} favorites")
        return

    marking = args.action == "favorite"
    found = favorites.search(table, args.name)
    group = args.group if marking else ""
    if found.empty and group:
        # A name that no saved ad has yet, but the company uses in others
        name = " ".join(args.name.split())
        row = {"company": name, "key": companies.normalize_company(name), "aliases": name}
        found = pd.DataFrame([{**row, "sector": companies.NOT_CLASSIFIED, "favorite": False}])
    if found.empty:
        raise SystemExit(f"No company matches {args.name!r}. See invoke company.list")
    if marking:
        # The employer behind the ads of a recruiter is unknown: it cannot be a target
        recruiters = found["sector"] == companies.RECRUITER
        for name in found.loc[recruiters, "company"]:
            print(f"{name} is a recruiter: it cannot be a favorite")
        found = found[~recruiters]
    # With a group, also those already marked: it moves them to it
    pending = found if group else found[found["favorite"] != marking]
    if pending.empty:
        for name in found["company"]:
            print(f"{name} is {'already' if marking else 'not'} a favorite")
    else:
        if len(pending) > 1 and not args.all:
            print(f"{len(pending)} companies match {args.name!r}:")
            pending = pending.iloc[_choose(pending["company"].tolist())]
        if pending.empty:
            print("Nothing changed")
            return
        if marking:
            favorites.mark(pending, group=group)
        else:
            favorites.unmark(pending)
        saved = favorites.load().set_index("company")["group"]
        for name in pending["company"]:
            if not marking:
                print(f"{name}: no longer a favorite")
            else:
                other = "" if saved.get(name, name) == name else f", as part of {saved[name]}"
                print(f"{name}: marked as favorite{other}")
        if marking:
            try:
                _collect_favorites(groups=sorted(set(saved.reindex(pending["company"]).dropna())))
                _exchange_rates()
            except RuntimeError as error:
                # Missing API key: the mark is saved anyway
                logger.warning("Vacancies not downloaded: %s", error)
    favorites_page.build()


def main(argv: list[str] | None = None) -> None:
    """Run the command line interface.

    Args:
        argv: Command line arguments (defaults to ``sys.argv[1:]``).
    """
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    args = _build_parser().parse_args(argv)
    ensure_data_dirs()
    if args.command == "init":
        logger.info("Data folders ready in %s", DATA_DIR)
    elif args.command in ("indeed", "eurostat", "ine"):
        from job_vacancies.sources import eurostat, indeed, ine

        if args.command == "indeed":
            indeed.update()
        elif args.command == "eurostat":
            eurostat.update()
        else:
            ine.update()
    elif args.command == "history":
        _history(args.force)
    elif args.command == "daily":
        _daily(args)
    elif args.command == "companies":
        _companies(args.force)
    elif args.command == "skills":
        _skills(args)
    elif args.command == "sectors":
        _sectors(args)
    elif args.command == "company":
        _company(args)
    elif args.command == "dashboards":
        from job_vacancies.visualization import dashboards, favorites_page

        if args.which in ("history", "all"):
            dashboards.build_history()
        if args.which in ("jooble", "all"):
            dashboards.build_jooble()
        if args.which in ("favorites", "all"):
            favorites_page.build()
