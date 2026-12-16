"""Tasks to choose target companies (favorites) for a closer study.

The favorites are private: they are saved in ``data/``, which is not versioned.

Examples::

    invoke company.list                      # every company, in alphabetical order
    invoke company.list --filter santander   # those with that text in the name
    invoke company.list --favorites          # only the favorites
    invoke company.favorite "Santander"          # asks which ones if several match
    invoke company.favorite "Santander" --all    # marks all the matches
    invoke company.favorite "bilbao vizcaya" --group BBVA   # another name of BBVA
    invoke company.unfavorite "Santander"
"""

# %% IMPORTS

import shlex

from invoke.context import Context
from invoke.tasks import task

from tasks.collect import CLI

# %% TASKS


# Exposed as "company.list"; the function name avoids shadowing the builtin
@task(
    name="list",
    help={
        "filter": "Text of the company name (case and accents do not matter).",
        "favorites": "Only the favorites.",
    },
)
def list_companies(ctx: Context, filter: str = "", favorites: bool = False) -> None:
    """List the companies in alphabetical order, with their ads, sector and favorite mark."""
    options = f" --filter={shlex.quote(filter)}" if filter else ""
    ctx.run(f"{CLI} company list{options}{' --favorites' if favorites else ''}")


@task(
    help={
        "name": "Company name, or part of it.",
        "all": "Mark every match without asking.",
        "group": "Company they belong to, if its name is different.",
    }
)
def favorite(ctx: Context, name: str, all: bool = False, group: str = "") -> None:
    """Mark a company as favorite, download its vacancies and rebuild their dashboard."""
    options = (" --all" if all else "") + (f" --group={shlex.quote(group)}" if group else "")
    # A terminal of its own, so that the command can ask which companies
    ctx.run(f"{CLI} company favorite{options} -- {shlex.quote(name)}", pty=True)


@task(help={"name": "Company name, or part of it.", "all": "Unmark every match without asking."})
def unfavorite(ctx: Context, name: str, all: bool = False) -> None:
    """Remove a company from the favorites and rebuild their dashboard."""
    ctx.run(f"{CLI} company unfavorite{' --all' if all else ''} -- {shlex.quote(name)}", pty=True)
