# CLAUDE.md

Guía para Claude Code en este repositorio. Lee `README.md` y `TODO.md` antes de empezar una tarea.

`TODO.md` lista las tareas pendientes. Mantenlo al día sin que el usuario lo pida: cuando una tarea
quede terminada, elimínala de `TODO.md` en el mismo commit.

## Proyecto

Recopilación de vacantes de empleo en Madrid, actuales e históricas, para análisis propios.

- Paquete: `src/job_vacancies/` · tareas: `tasks/` (invoke) · tests: `tests/` (pytest).
- Python `~3.11`, Poetry 1.8, entorno virtual en `.venv` (`source .venv/bin/activate`).
- Una fuente por módulo en `src/job_vacancies/sources/`, con funciones `parse` (sin red, testable),
  `download` y `update` o `collect_daily` (guardan en `data/raw/<fuente>/`).
- Los datos se guardan en parquet. Los snapshots diarios van en `date=YYYY-MM-DD/` (ver
  `storage.py`).
- Las claves de API y contraseñas van en `.credentials` en la raíz (sintaxis `.env`, no se
  versiona; plantilla en `.credentials.example`), leídas con `job_vacancies.settings`. Nunca las
  imprimas ni las escribas en código.
- Jooble permite 100 peticiones al día por clave: una ejecución no pasa de 50
  (`jooble.MAX_DAILY_REQUESTS`). Cuenta las llamadas al probar con datos reales.
- `collect.daily` guarda también las remotas del resto de España (`query_location` = `España`,
  reglas en `remote.py`). Solo van en las tablas de ofertas: las gráficas y rankings son de Madrid.
- El usuario lanza a mano (no lo programes) `invoke collect.history` (Indeed, Eurostat, INE; de
  vez en cuando) e `invoke collect.daily` (Jooble; incremental, hasta a diario). Cada una genera
  su propio dashboard (`historico_vacantes.html` y `ofertas_jooble.html`). Las comprobaciones de
  frescura y cuota están en `freshness.py`, `history.py` y `sources/jooble.py`: no las quites.
- Las áreas (datos e IA, y ciberseguridad; `areas.py`) se muestran siempre separadas, por decisión del
  usuario: no las sumes en una gráfica ni en un ranking. Las ofertas que juntan las dos van dentro de
  ciberseguridad con la etiqueta «ciber + datos», y en su propia tabla al final de la página. Lo que encuentra la
  búsqueda de ciberseguridad y no es de ninguna área es ruido y no cuenta.
- Los caminos profesionales que compara el usuario (arquitecto de IA, líder de DS y líder de IA) están
  en `careers.py`: cada oferta va a uno solo y las copias cuentan una vez. Con tan pocas ofertas, no los
  cruces con las skills una a una ni en los mapas de calor de favoritas.
- Las ofertas de empresas que buscan expertos para entrenar IA (`ai_training.py`,
  `reference/ai_training.csv`) se etiquetan y se ocultan por defecto en las tablas: no las borres.
- Los salarios en otra moneda (`currency.py`, cambio del BCE en `sources/ecb.py`) solo se convierten
  para mostrarlos en las tablas: no los metas en las gráficas ni en las medianas.
- No se versiona `data/` (salvo los `.gitkeep`) ni los dashboards `ofertas_jooble.html` (el repo es
  público y no están confirmadas las condiciones de Jooble para republicar sus ofertas) y
  `empresas_favoritas.html` (privado). No subas ningún dashboard sin que el usuario lo pida. Se generan
  con `invoke dashboards.build` desde los datos guardados, y los cálculos van en `analysis.py`.
- Las columnas derivadas del texto de las ofertas (rol, nivel, salario...) salen de los
  diccionarios de `enrichment.py`, y las skills de `reference/skills.csv` (`skills.py`); ambos
  generan la leyenda del dashboard: cambia los sinónimos solo ahí. El usuario amplía las skills con
  `invoke skills.add`: no quites las suyas.
- Las skills de IA generativa y de «Gestión y estrategia» son familias aparte de las técnicas
  (`skills.GEN_AI`, `skills.MANAGEMENT`): las gráficas comparan ofertas con gestión y sin gestión, y no
  se cruzan con el salario. No añadas a gestión palabras ambiguas como «estratégico» o «liderar».
- El sector de las empresas está en `reference/companies.csv` (versionado; `companies.py`): lista
  de recruiters, Wikidata y palabras clave, sin LLM ni API de pago (decisión del usuario). Las
  filas con `source` = `manual` no se sobrescriben nunca. Las palabras clave del usuario
  (`reference/sector_keywords.csv`, `invoke sectors.add`) mandan sobre todo lo demás.
- Las empresas favoritas del usuario (`favorites.py`, `invoke company.*`) son privadas: van en
  `data/processed/`, nunca en `reference/` ni en nada versionado (tampoco como ejemplo en el README,
  los tests o los commits). Al marcarlas se descargan todas sus vacantes
  (`sources/jooble_companies.py`, en `company_ads/`), que solo se usan en `empresas_favoritas.html`
  (`visualization/favorites_page.py`): no las mezcles con el resto ni con `companies.csv`. Ese
  dashboard debe leerse igual con 2 que con 20 empresas: una fila por empresa, sin colores por
  empresa.

## Trabajo con el usuario

- El usuario escribe en español: responde en español.
- En tareas largas, muestra antes un plan breve y espera su aprobación.
- Cuando el usuario diga "solo responde" o similar, responde sin editar archivos.
- Commit, push y tags solo cuando el usuario lo pida.

## Idioma

- **Español:** README y cualquier Markdown, y todo texto de los dashboards HTML.
- **Inglés:** el código Python: nombres, comentarios, docstrings y cabeceras.

## Convenciones de código

- Type hints en todo (mypy `strict`), docstrings estilo Google y comentarios que expliquen el
  *porqué*.
- Las rutas salen de `job_vacancies.config` (nunca escritas a mano).

## Comandos

```bash
invoke dev.all          # formato, lint, mypy y pytest: antes de cada commit
invoke collect.history  # histórico + su dashboard
invoke collect.daily    # Jooble + su dashboard
invoke dashboards.build # regenera los dashboards sin descargar
```

Los tests no deben necesitar red (simula las respuestas). Las pruebas con descargas reales llevan
`@pytest.mark.slow` y solo se lanzan con `invoke dev.test --slow`.

## Versiones

1. Sube la versión en `pyproject.toml` y `src/job_vacancies/__init__.py`.
2. Añade una fila a **Versiones** en el README.
3. `invoke dev.all`, commit con un mensaje Conventional Commits y tag anotado `vX.Y.Z`.

## Detalles

- La shell es bash 3.2: mantén los comandos simples.
- Poetry 1.8.3 necesita `pkginfo>=1.12,<2` en su propio entorno para leer paquetes recientes.
