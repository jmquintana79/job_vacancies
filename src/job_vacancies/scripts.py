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
from collections import Counter
from typing import TYPE_CHECKING

from job_vacancies import __version__
from job_vacancies.config import DATA_DIR, DASHBOARDS_DIR, ensure_data_dirs

if TYPE_CHECKING:
    import pandas as pd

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
    daily.add_argument("--queries", nargs="+", default=["data scientist"], help="Keyword searches.")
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

    dashboards = commands.add_parser("dashboards", help="Build the HTML dashboards.")
    dashboards.add_argument("--which", choices=("history", "jooble", "all"), default="all")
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
    from job_vacancies.visualization import dashboards

    try:
        path = jooble.collect_daily(
            location=args.location,
            queries=tuple(args.queries),
            max_ads=args.max_ads,
            full=args.full,
            force=args.force,
        )
    except RuntimeError as error:
        # Missing API key: a clear message instead of a traceback
        raise SystemExit(str(error)) from None
    if path is not None:
        _companies(force=False, build=False)
    _exchange_rates()
    dashboards.build_jooble()


def _exchange_rates() -> None:
    """Save the exchange rate of the ads with a salary in another currency."""
    import requests

    from job_vacancies.sources import ecb

    ads = _saved_ads()
    if ads.empty:
        return
    try:
        ecb.update(ads)
    except (requests.RequestException, KeyError, ValueError) as error:
        # Only a help to read the tables: the next run tries again
        logger.warning("Exchange rates not updated (%s): salaries shown as published", error)


def _companies(force: bool, build: bool = True) -> None:
    """Add the companies of the saved ads to companies.csv and classify the new ones."""
    from job_vacancies import companies
    from job_vacancies.config import source_dir
    from job_vacancies.storage import load_snapshots
    from job_vacancies.visualization import dashboards

    ads = load_snapshots(source_dir("jooble") / "ads")
    if ads.empty:
        logger.warning("No Jooble ads saved yet: run invoke collect.daily first")
        return
    try:
        companies.update(ads["company"], force=force)
    except OSError as error:
        # The sector is a bonus: a problem with the CSV must not lose the day's download
        logger.warning("Companies not updated (%s): the dashboard keeps the old sectors", error)
    if build:
        dashboards.build_jooble()


def _saved_ads() -> "pd.DataFrame":
    """Saved Jooble ads (empty before the first download)."""
    from job_vacancies.config import source_dir
    from job_vacancies.storage import load_snapshots

    return load_snapshots(source_dir("jooble") / "ads")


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
    from job_vacancies.visualization import dashboards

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
                dashboards.build_jooble()
            return
        print(f"Saved {skill.name} ({skill.family}). Synonyms: {synonyms}")
        if not ads.empty:
            found = enrichment.enrich(ads)
            found = found[found["skills"].map(lambda names: skill.name in names)]
            print(f"Found in {len(found)} of {len(ads)} ads")
            for title in found["title"].head(5):
                print(f"  - {title}")
            dashboards.build_jooble()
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
    from job_vacancies.visualization import dashboards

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
            dashboards.build_jooble()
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
    elif args.command == "dashboards":
        from job_vacancies.visualization import dashboards

        if args.which in ("history", "all"):
            dashboards.build_history()
        if args.which in ("jooble", "all"):
            dashboards.build_jooble()
