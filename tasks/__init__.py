"""Invoke tasks for the project.

Each module is exposed as a namespace, e.g. ``invoke dev.test``.
List every available task with ``invoke --list``.
"""

# %% IMPORTS

from invoke.collection import Collection

from tasks import collect, company, dashboards, dev, sectors, skills

# %% NAMESPACES

ns = Collection()
ns.add_collection(Collection.from_module(collect))
ns.add_collection(Collection.from_module(company))
ns.add_collection(Collection.from_module(dashboards))
ns.add_collection(Collection.from_module(dev))
ns.add_collection(Collection.from_module(sectors))
ns.add_collection(Collection.from_module(skills))
