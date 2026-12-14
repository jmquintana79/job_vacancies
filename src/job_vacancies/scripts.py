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
    job-vacancies indeed                # one source, always downloaded (also eurostat, ine)
"""

import argparse
import logging

from job_vacancies import __version__
from job_vacancies.config import DATA_DIR, DASHBOARDS_DIR, ensure_data_dirs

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
    """Download the new Jooble ads and rebuild their dashboard when something was saved."""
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
    dashboard = DASHBOARDS_DIR / f"{dashboards.JOOBLE_NAME}.html"
    if path is not None:
        _companies(force=False, build=False)
    if path is not None or not dashboard.is_file():
        dashboards.build_jooble()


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
        return
    if build:
        dashboards.build_jooble()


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
    elif args.command == "dashboards":
        from job_vacancies.visualization import dashboards

        if args.which in ("history", "all"):
            dashboards.build_history()
        if args.which in ("jooble", "all"):
            dashboards.build_jooble()
