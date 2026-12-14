"""Data sources of job vacancies: one module per provider.

- ``indeed``: Indeed Hiring Lab job postings index for Spain (daily, national, since 2020).
- ``eurostat``: Eurostat job vacancy statistics ``jvs_q_nace2`` (quarterly, national).
- ``ine``: INE ETCL vacancies by autonomous community and by sector (quarterly).
- ``jooble``: Jooble REST API, ad by ad (current ads; needs a free API key).
"""

from job_vacancies.sources import eurostat, indeed, ine, jooble

__all__ = ["eurostat", "indeed", "ine", "jooble"]
