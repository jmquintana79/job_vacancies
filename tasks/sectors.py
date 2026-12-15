"""Tasks for the company keywords that give a sector (``reference/sector_keywords.csv``).

A keyword matches whole words of the company name, whatever the case and accents. It wins over
the automatic sector, but not over the ``manual`` rows of ``reference/companies.csv``.

Examples::

    invoke sectors.suggest
    invoke sectors.add --keyword "ebury" --sector "Banca y finanzas"
    invoke sectors.list
"""

# %% IMPORTS

import shlex

from invoke.context import Context
from invoke.tasks import task

from tasks.collect import CLI

# %% TASKS


@task(
    help={
        "keyword": "Word or phrase of the company name.",
        "sector": "One of the sectors shown by sectors.list.",
        "force": "Change the sector of a keyword that already exists.",
    }
)
def add(ctx: Context, keyword: str, sector: str, force: bool = False) -> None:
    """Link a company keyword to a sector and rebuild the Jooble dashboard."""
    options = f"--sector={shlex.quote(sector)}" + (" --force" if force else "")
    ctx.run(f"{CLI} sectors add {options} -- {shlex.quote(keyword)}")


# Exposed as "sectors.list"; the function name avoids shadowing the builtin
@task(name="list")
def list_keywords(ctx: Context) -> None:
    """List the keywords in alphabetical order, and the sectors available."""
    ctx.run(f"{CLI} sectors list")


@task(help={"top": "Companies shown (default: 40)."})
def suggest(ctx: Context, top: int = 40) -> None:
    """Show the companies without a sector, those with most ads first."""
    ctx.run(f"{CLI} sectors suggest --top {top}")
