"""Dashboard tasks for pyinvoke.

Examples::

    invoke dashboards.build                 # all, from the data saved in data/raw (no downloads)
    invoke dashboards.build --name jooble   # history, jooble or favorites
    invoke dashboards.open --name historico_vacantes
"""

# %% IMPORTS

from invoke.context import Context
from invoke.tasks import task

# Folder of the generated dashboards, relative to the project root
DASHBOARDS_DIR = "dashboards"

# %% TASKS


@task(help={"name": "history, jooble, favorites or all (default)."})
def build(ctx: Context, name: str = "all") -> None:
    """Build the dashboards from the saved data, without downloading anything."""
    ctx.run(f"poetry run job-vacancies dashboards --which {name}")


# Exposed as "dashboards.open"; the function name avoids shadowing the builtin
@task(name="open", help={"name": "Dashboard to open (file name without .html) or all (default)."})
def open_dashboards(ctx: Context, name: str = "all") -> None:
    """Open the dashboards in the default browser (macOS)."""
    paths = f"{DASHBOARDS_DIR}/*.html" if name == "all" else f"{DASHBOARDS_DIR}/{name}.html"
    ctx.run(f"open {paths}")
