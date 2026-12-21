"""Data collection tasks for pyinvoke.

The historical sources and the Jooble ads are collected and published apart: the former
change a few times a year, the latter can be downloaded every day.

Examples::

    invoke collect.history            # Indeed, Eurostat and INE if new data is possible
    invoke collect.history --force    # download them anyway
    invoke collect.daily              # new data and cybersecurity ads in Madrid since the last run
    invoke collect.daily --full       # every ad, ignoring the previous runs
    invoke collect.companies          # classify the new companies (also done by daily)
    invoke collect.companies --force  # classify every company again, except manual rows
"""

# %% IMPORTS

from invoke.context import Context
from invoke.tasks import task

# Every task runs inside the Poetry virtual environment
CLI = "poetry run job-vacancies"

# %% TASKS


@task(help={"force": "Download even if no new data is expected."})
def history(ctx: Context, force: bool = False) -> None:
    """Update the historical series and, if they changed, their dashboard."""
    ctx.run(f"{CLI} history{' --force' if force else ''}")


@task(
    help={
        "location": "Jooble location (default: Comunidad de Madrid).",
        "queries": "Keyword searches separated by commas (default: data scientist and ciberseguridad).",
        "max_ads": "Most recent new ads kept of each field (default: 1500).",
        "full": "Search every ad, not only those published since the last run.",
        "force": "Run even if the last run was less than an hour ago.",
    }
)
def daily(
    ctx: Context,
    location: str = "Comunidad de Madrid",
    queries: str = "",
    max_ads: int = 1500,
    full: bool = False,
    force: bool = False,
) -> None:
    """Save the new Jooble ads since the last run and rebuild their dashboard."""
    quoted = " ".join(f'"{query.strip()}"' for query in queries.split(","))
    options = f'--location "{location}" --max-ads {max_ads}'
    options += f" --queries {quoted}" if queries.strip() else ""
    options += (" --full" if full else "") + (" --force" if force else "")
    ctx.run(f"{CLI} daily {options}")


@task(help={"force": "Classify every company again, except the manual rows."})
def companies(ctx: Context, force: bool = False) -> None:
    """Unify the company names, classify their sector and rebuild the Jooble dashboard."""
    ctx.run(f"{CLI} companies{' --force' if force else ''}")
