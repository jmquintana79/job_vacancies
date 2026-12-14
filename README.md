# Job Vacancies

Recopilación y análisis de vacantes de empleo en Madrid, actuales e históricas, para hacer análisis
propios.

## Fuentes de datos

| Fuente | Qué da | Frecuencia | Ámbito | Clave | Estado |
| --- | --- | --- | --- | --- | --- |
| [Indeed Hiring Lab](https://github.com/hiring-lab/job_postings_tracker) | Índice de ofertas (100 = 1-feb-2020) | Diaria, desde 2020 | España (nacional) | No | Implementada |
| [Eurostat `jvs_q_nace2`](https://ec.europa.eu/eurostat/databrowser/view/jvs_q_nace2/default/table) | Vacantes, puestos ocupados y tasa de vacantes por sector | Trimestral | España (nacional) | No | Implementada |
| [Jooble API](https://jooble.org/api/about) | Ofertas una a una (título, empresa, ubicación, salario si lo hay, fecha, tipo de jornada, extracto) | Incremental, lanzada a mano | Comunidad de Madrid, puestos de data scientist | Sí (gratis, 100 peticiones/día, una clave por país) | Implementada (clave de es.jooble.org) |
| [INE ETCL](https://www.ine.es/dyngs/INEbase/operacion.htm?c=Estadistica_C&cid=1254736045053&menu=resultados&idp=1254735976596) | Vacantes por comunidad autónoma (tabla 6064) y por sector (6048, España entera) | Trimestral, desde 2013-T3 | Comunidad de Madrid y España | No | Implementada |
| [InfoJobs API](https://developer.infojobs.net/) | Ofertas una a una | Diaria | Madrid | Sí (registrar app) | Pendiente |

No existe en abierto un histórico oferta a oferta de Madrid: `invoke collect.daily` lo va
construyendo desde la primera ejecución. Cada ejecución pide solo las ofertas publicadas desde la
anterior (filtro `datecreatedfrom`, con un día de solape), descarta las ya guardadas por `id`, se
queda con las 1.500 más recientes y las añade al snapshot del día. No hace falta lanzarlo todos los
días: si pasan muchos días, recoge todo lo publicado desde entonces (hasta 1.500 ofertas y 15
peticiones de las 100 diarias). La búsqueda "data scientist" devuelve también otros puestos de
datos; las columnas `seniority` (principal, lead, senior, junior, unspecified) e
`is_data_scientist`, deducidas del título, permiten filtrar.

Licencia de Indeed: CC BY 4.0, hay que citar a Indeed Hiring Lab al publicar análisis.

Adzuna se descartó: tras 25 llamadas de prueba exige un plan de pago.

## Estructura

```
src/job_vacancies/
    config/       rutas del proyecto (`data/`, `dashboards/`)
    sources/      un módulo por fuente: indeed, eurostat, ine, jooble
    analysis.py   agregaciones: series anuales, estacionalidad, crecimiento por sector y región
    visualization/ dashboards HTML (Plotly, un fichero autocontenido)
    settings.py   claves y contraseñas leídas de `.credentials`
    storage.py    parquet y snapshots diarios particionados (`date=YYYY-MM-DD/`)
    scripts.py    CLI `job-vacancies`
data/
    raw/<fuente>/ descargas tal cual (no se versiona)
    interim/      datos limpios o combinados
    processed/    tablas finales para análisis
notebooks/        análisis exploratorios
dashboards/       dashboards HTML generados (se versiona el histórico; el de Jooble no)
tasks/            tareas de invoke
tests/            pytest
```

## Instalación

```bash
poetry install
cp .credentials.example .credentials    # y rellena las claves
source .venv/bin/activate
```

## Uso

El histórico y las ofertas de Jooble se recogen y publican por separado, cada uno con su
dashboard:

```bash
invoke collect.history          # Indeed, Eurostat e INE -> dashboards/historico_vacantes.html
invoke collect.history --force  # descarga aunque no se esperen datos nuevos
invoke collect.daily            # ofertas nuevas de Jooble -> dashboards/ofertas_jooble.html
invoke collect.daily --full     # todas las ofertas, ignorando las ejecuciones anteriores
invoke dashboards.build         # regenera los dos dashboards sin descargar (--name history|jooble)
invoke dashboards.open
invoke dev.all                  # formato, lint, mypy y tests
```

### Comprobaciones de seguridad

Ninguna de las dos recogidas se cae por un fallo de red o de cuota: avisan por terminal y siguen.

- **Histórico** (`freshness.py`, `history.py`): cada fuente guarda en `data/raw/<fuente>/_state.json`
  la última comprobación y el último periodo descargado. No se descarga si el siguiente dato no
  puede haber salido todavía (Indeed se actualiza semanalmente; Eurostat e INE, un trimestre
  después más unos 70 días de retraso de publicación) ni si se comprobó hace menos de 7 días. Si
  ninguna fuente trae datos nuevos, el dashboard no se regenera.
- **Jooble**: cuenta las peticiones del día en `data/raw/jooble/_quota.json` y se para en 95 de
  las 100 diarias (y en 50 por ejecución). También para si la API responde 429 o 403 (cuota agotada
  o clave rechazada) o si falla la red, y guarda lo descargado hasta entonces. Una ejecución a
  menos de 60 minutos de la anterior se salta (`--force` para forzarla).

Los snapshots de Jooble se leen todos juntos con `job_vacancies.storage.load_snapshots`.

## Versiones

| Versión | Cambios |
| --- | --- |
| 0.1.0 | Estructura inicial, fuentes Indeed, Eurostat, INE y Jooble, dashboard del mercado de vacantes |
