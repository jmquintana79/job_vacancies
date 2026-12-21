"""Tasks for the dictionary of skills (``reference/skills.csv``).

Case, accents, spaces, hyphens and punctuation do not matter; translations and other spellings
go in the synonyms. A ``*`` stands for any ending (``statistic*``).

Examples::

    invoke skills.add --name "Ciberseguridad" --family Dominio --synonyms "cyber, cybersecurity"
    invoke skills.add --name "Ciberseguridad" --family Dominio --synonyms "infosec"  # one more
    invoke skills.list
    invoke skills.suggest --top 60
"""

# %% IMPORTS

import shlex

from invoke.context import Context
from invoke.tasks import task

from tasks.collect import CLI

# %% TASKS


@task(
    help={
        "name": "Skill name; it is also searched in the ads.",
        "family": "Lenguajes, ML / IA, Ingeniería de datos, Cloud, BI, MLOps, IA generativa, "
        "Ciberseguridad, Idiomas, Dominio or Gestión y estrategia.",
        "synonyms": "Other ways to write it, separated by commas.",
        "force": "Add it even if another skill already finds that name.",
    }
)
def add(ctx: Context, name: str, family: str, synonyms: str = "", force: bool = False) -> None:
    """Add a skill (or synonyms to an existing one) and rebuild the Jooble dashboard."""
    options = f"--family={shlex.quote(family)} --synonyms={shlex.quote(synonyms)}"
    options += " --force" if force else ""
    ctx.run(f"{CLI} skills add {options} -- {shlex.quote(name)}")


# Exposed as "skills.list"; the function name avoids shadowing the builtin
@task(name="list")
def list_skills(ctx: Context) -> None:
    """List the skills in alphabetical order, with their number of ads."""
    ctx.run(f"{CLI} skills list")


@task(
    help={"top": "Phrases and words shown (default: 40).", "min_ads": "Minimum ads (default: 4)."}
)
def suggest(ctx: Context, top: int = 40, min_ads: int = 4) -> None:
    """Show frequent phrases of the ads that are not a skill yet (you choose)."""
    ctx.run(f"{CLI} skills suggest --top {top} --min-ads {min_ads}")
