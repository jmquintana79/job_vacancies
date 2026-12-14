"""Development tasks for pyinvoke: tests, linting, formatting and type checks.

Examples::

    invoke dev.all                # format, lint, type-check and test
    invoke dev.test
    invoke dev.test --slow        # also the tests that download real data
    invoke dev.lint
    invoke dev.format             # rewrite files
    invoke dev.format --check     # only report files that would change
    invoke dev.typecheck
"""

# %% IMPORTS

from invoke.context import Context
from invoke.tasks import task

# Every task runs inside the Poetry virtual environment
RUN = "poetry run"

# Folders checked by the linters
SOURCES = "src tests tasks"

# Folders type-checked by mypy (tests are left out: fixtures and asserts add noise)
TYPED_SOURCES = "src tasks"

# %% TASKS


@task(help={"slow": "Also run the slow tests that download real data (network)."})
def test(ctx: Context, slow: bool = False) -> None:
    """Run the test suite (by default fast and without network access)."""
    # The slow tests are deselected in pyproject.toml; an empty marker expression selects all
    markers = ' -m ""' if slow else ""
    ctx.run(f"{RUN} pytest{markers}")


@task
def lint(ctx: Context) -> None:
    """Check the code with ruff (without fixing anything)."""
    ctx.run(f"{RUN} ruff check --no-fix {SOURCES}")


# Exposed as "dev.format"; the function name avoids shadowing the builtin
@task(name="format", help={"check": "Only report files that would be reformatted."})
def format_code(ctx: Context, check: bool = False) -> None:
    """Format the code with ruff."""
    ctx.run(f"{RUN} ruff format {'--check ' if check else ''}{SOURCES}")


@task
def typecheck(ctx: Context) -> None:
    """Type-check the code with mypy (strict mode, see pyproject.toml)."""
    ctx.run(f"{RUN} mypy {TYPED_SOURCES}")


# Exposed as "dev.all"; runs the tasks below in order and stops at the first failure
@task(name="all", pre=[format_code, lint, typecheck, test])
def all_checks(ctx: Context) -> None:
    """Format, lint, type-check and test: run it before each commit."""
