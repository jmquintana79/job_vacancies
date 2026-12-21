# Job Vacancies

Recopilación y análisis de vacantes de empleo en Madrid, actuales e históricas, para seguir el
mercado de datos (data science, data engineering, analytics) y de ciberseguridad, y apoyar una búsqueda de puestos
senior, lead y principal.

El proyecto combina dos tipos de datos:

- **Histórico agregado** (Indeed Hiring Lab, Eurostat, INE): cuánta demanda hay, en qué sectores y
  regiones, y cómo evoluciona y varía a lo largo del año. No dice qué puestos ni qué salarios.
- **Ofertas una a una** (Jooble): título, empresa, salario, modalidad y skills de las ofertas de
  datos y de ciberseguridad de la Comunidad de Madrid. No existe en abierto un histórico así, de modo que el proyecto
  lo construye a partir de la primera descarga.

## Inicio rápido

```bash
poetry install
cp .credentials.example .credentials    # y pon tu clave de Jooble
source .venv/bin/activate

invoke collect.history     # series históricas + dashboards/historico_vacantes.html
invoke collect.daily       # ofertas nuevas de Jooble + ofertas_jooble.html y empresas_favoritas.html
invoke dashboards.open
```

## Dashboards

Ficheros HTML autocontenidos (funcionan sin conexión; Plotly va incrustado). Se generan por
separado porque se actualizan a ritmos distintos, y cada uno enlaza al otro.

### `historico_vacantes.html`: mercado de vacantes en España y Madrid

Se genera con `invoke collect.history`. Está organizado por fuente:

- **Resumen**: índice de Indeed del año frente al anterior, vacantes en Madrid en el último
  trimestre, peso de Madrid en España y variación de las vacantes TIC.
- **Indeed**: índice medio anual y estacionalidad de las ofertas nuevas por mes (perfil medio y
  mapa de calor año × mes): qué meses se publica más.
- **Eurostat**: vacantes anuales de los sectores de interés (TIC, finanzas y seguros, actividades
  científicas, industria, sanidad), qué sectores crecen o caen en el último año y tasa de vacantes
  por sector.
- **INE**: vacantes de Madrid y su peso en España, ranking de comunidades por crecimiento,
  estacionalidad trimestral de Madrid frente a España y vacantes anuales por sector (incluye
  energía, que Eurostat no publica para España).

Se versiona en el repositorio.

### `ofertas_jooble.html`: tus ofertas de datos y ciberseguridad en la Comunidad de Madrid

Se genera con `invoke collect.daily`, con todas las ofertas guardadas. Los botones de arriba cambian de
área: datos e IA o ciberseguridad (ver [Áreas](#áreas-datos-e-ia-y-ciberseguridad)). Cada una tiene sus
gráficas y sus tablas:

- **Caminos profesionales** (solo en datos e IA): compara tres opciones de carrera, una por columna, con
  sus ofertas, niveles, tipo de IA, salario, skills, sectores y empresas; dos gráficas (familias de skills y
  salario de cada camino), y la lista de ofertas de cada una. Las
  reglas están en [`careers.py`](src/job_vacancies/careers.py): **arquitecto de IA** (puestos de IA con
  «arquitecto», «architect», «plataforma» o «platform» en el título), **líder de DS** (data scientist o
  ML/AI engineer de nivel senior o más, con tipo de IA «ML clásico» o «híbrida»; los data scientist lead o
  principal, también si no lo aclaran) y **líder de IA** (puestos de IA de
  nivel lead o de coordinación, salvo los de solo ML clásico). Cada oferta va a un solo camino, las copias
  cuentan una vez y no están las junior ni las de entrenar IA. Las cifras son de Madrid; las remotas solo
  se cuentan y salen en las listas.
- **Perfil**: ofertas por rol y modalidad.
- **Skills: con gestión y sin gestión**: qué se pide en las ofertas con algo de gestión (mencionan una
  skill de «Gestión y estrategia» o son de nivel lead) y en el resto, con dos barras por fila. Hay una gráfica por
  familias de skills, otra con las 12 skills técnicas más pedidas y otra con las de IA generativa. La
  cuarta compara cuánto se piden las skills de gestión de senior en adelante y en el resto.
- **Cruces principales**: rol vs skills, seniority vs skills, skills vs salario y modalidad vs
  banda salarial. Llevan solo las skills técnicas, con toda la IA generativa junta en una columna; la de
  salario no lleva ni IA generativa ni gestión, que tienen muy pocos salarios.
- **Más cruces**: salario por rol y por sector de la empresa. Salen todos los roles y sectores con
  ofertas, y sin salarios la fila queda vacía.

  En las gráficas de salario por rol y por skill, cada grupo tiene tres barras: los mínimos, los
  puntos medios y los máximos de sus ofertas (una oferta con un solo importe cuenta igual en las
  tres). La de sectores solo tiene la de los máximos. La caja va del P25 al P75, la marca es la
  mediana, los bigotes llegan a los extremos reales y cada punto es una oferta. Con menos de 10
  salarios el grupo sale en gris y con los puntos huecos («muestra baja»); con menos de 3 solo se
  ven los puntos, y en la de skills no aparece. No se usan los salarios en otra moneda.
- **Fecha de publicación**: ofertas por mes.
- **Sectores** y **Empresas**: tablas ordenadas por número de ofertas del área (en datos e IA, las de
  los roles data scientist, ML/AI engineer y data analyst) de cualquier nivel, desglosadas por nivel, incluido
  «Desconocido». Se ven las 10 primeras filas y el resto con scroll (ver
  [Sector de las empresas](#sector-de-las-empresas)). Encima de la tabla de sectores, una gráfica
  de barras con las ofertas de cada uno (sin las de empresas sin clasificar).
- **Ofertas por nivel**: todas las ofertas del área menos las junior, una tabla plegable por nivel
  (principal, lead, senior, medio y desconocido), con enlace, empresa, sector,
  ubicación (Madrid o remoto de España), rol, tipo de IA (generativa, ML clásico, híbrida o sin aclarar), camino profesional, skills y salario. Se ven las 10 más recientes de cada nivel y el resto con scroll.
  En datos e IA, la primera tabla es **Industria y medioambiente**: las de empresas de Energía y utilities,
  Industria y automoción, y Sostenibilidad y medioambiente, de cualquier nivel (también salen en el suyo).
- **Filtros**: el ▾ de cada cabecera de esas tablas abre la lista de valores de la columna, con
  casillas y buscador. Los filtros de varias columnas se combinan, afectan solo a su tabla (no a
  las gráficas) y se pierden al recargar la página. Una oferta con varias skills aparece si tiene
  alguna de las marcadas; el salario se filtra por banda.
- **Ofertas de entrenar IA**: las de las empresas de
  [`reference/ai_training.csv`](reference/ai_training.csv), que buscan expertos para entrenar y
  evaluar modelos, llevan la etiqueta «Entrenar IA» y salen ocultas al abrir la página. Casi todas
  son encargos sueltos en remoto. La casilla sobre las tablas las muestra en todas a la vez. Para
  añadir una empresa, escríbela en ese CSV con el mismo nombre que en `companies.csv`.
- **Leyenda** con la taxonomía usada para clasificar las ofertas.
- **Ofertas de ciberseguridad relacionadas con datos**: al final de la página y siempre a la vista, sea
  cual sea el área elegida, todas las que juntan las dos cosas en una sola tabla, sin las junior.

Cada gráfico indica cuántas ofertas usa (`n = X de N`): hoy muchos cruces tienen poco dato
(sobre todo los de salario) y ganarán fiabilidad con cada descarga.

**No se versiona** (está en `.gitignore`): el repositorio es público y lleva ofertas de Jooble
incrustadas, y no están confirmadas sus condiciones para republicarlas.

### `empresas_favoritas.html`: estudio de tus empresas objetivo

Se actualiza solo al marcar o desmarcar una empresa y con `collect.daily` (ver
[Empresas favoritas](#empresas-favoritas)). Todas las gráficas tienen una fila por empresa, así que
se leen igual con dos favoritas que con veinte:

- **Comparación**: vacantes, las de los últimos 30 días, y porcentaje de datos e IA, de ciberseguridad, de senior o más y
  de remoto o híbrido, con el salario mediano.
- **Cuándo contratan**: vacantes por mes del año (media de los años completos) y por año. Debajo, la
  estacionalidad de todo el mercado (Indeed en España, INE en Madrid) como referencia.
- **Puestos y niveles**: cómo se reparten las vacantes de cada área en cada empresa (el porcentaje es
  sobre esas vacantes, no sobre el total).
- **Skills** y **salarios** de cada empresa, con vacantes de cualquier puesto.
- **Ofertas** de cada área, en tablas separadas y sin las junior, de la más reciente a la más antigua.

**No se versiona** (está en `.gitignore`): es privado.

## Fuentes de datos

| Fuente | Qué da | Ámbito | Datos nuevos | Clave |
| --- | --- | --- | --- | --- |
| [Indeed Hiring Lab](https://github.com/hiring-lab/job_postings_tracker) | Índice diario de ofertas publicadas (1-feb-2020 = 100), total y nuevas | España (sin sectores) | Valor diario; el fichero se actualiza cada semana | No |
| [Eurostat `jvs_q_nace2`](https://ec.europa.eu/eurostat/databrowser/view/jvs_q_nace2/default/table) | Vacantes, puestos ocupados y tasa de vacantes por sector NACE, desde 2001 | España | Trimestral; para España va con retraso (último dato 2025-T4 en dic-2026) | No |
| [INE ETCL](https://www.ine.es/dyngs/INEbase/operacion.htm?c=Estadistica_C&cid=1254736045053&menu=resultados&idp=1254735976596) | Vacantes por comunidad autónoma (tabla 6064) y por sector (6048), desde 2013-T3 | Comunidades y España | Trimestral, unos 2,5 meses después del cierre del trimestre | No |
| [Jooble API](https://jooble.org/api/about) | Ofertas una a una: título, empresa, ubicación, fecha, salario (si lo hay), tipo de jornada, portal de origen, enlace y extracto de ~270 caracteres | Comunidad de Madrid, búsquedas "data scientist" y "ciberseguridad", y remotas del resto de España | Cuando se lance `collect.daily` (incremental) | Sí: gratis, 100 peticiones/día, una clave por país |

Notas:

- Licencia de Indeed: CC BY 4.0; hay que citar a Indeed Hiring Lab al publicar análisis.
- Basta con lanzar `invoke collect.history` una vez al mes (o cada semana para tener Indeed al día).
- Descartadas: **Adzuna** (de pago tras 25 llamadas de prueba), **Careerjet** (prohíbe guardar los
  datos) y el **scraping** de portales (contra sus condiciones de uso). **InfoJobs** está
  pendiente de comprobar si acepta apps nuevas.

## Clasificación de las ofertas

Jooble solo da título y extracto, así que las columnas de análisis se deducen del texto con
diccionarios de sinónimos (inglés y español, sin tildes ni mayúsculas) que unifican cada concepto
en un valor canónico, por ejemplo "IA", "AI" e "inteligencia artificial" → `IA`. Las skills están
en [`reference/skills.csv`](reference/skills.csv), que puedes ampliar (ver [Añadir
skills](#añadir-skills)); el resto de diccionarios, en
[`enrichment.py`](src/job_vacancies/enrichment.py). La leyenda del dashboard se genera a partir de
ellos.

| Columna | Valores | De dónde sale |
| --- | --- | --- |
| `role` | data scientist, ML/AI engineer, data engineer, data architect, BI, ciberseguridad, data analyst, business analyst, gestión de proyectos, otros | Título; el extracto solo corrige los títulos que engañan («Agile Delivery Leader - Data & Analytics» es un Scrum Master) |
| `cyber_data` | Sí o no: el puesto junta ciberseguridad y datos o IA | Título; el extracto solo cuenta si describe el trabajo, no si enumera los servicios de la empresa |
| `seniority` | principal, lead, senior, medio, junior, sin dato | Título; si no lo dice, extracto (solo senior, medio y junior junto al nombre del puesto) |
| `work_mode` | híbrido, remoto, presencial, sin dato | Título y extracto |
| `skills` | Lista de skills de `reference/skills.csv`, por familia: lenguajes, ML / IA, IA generativa, ingeniería de datos, cloud, BI, MLOps, ciberseguridad, idiomas, dominio (el tema del trabajo, como ciberseguridad) y gestión y estrategia | Título y extracto |
| `ai_kind` | Tipo de IA que pide: generativa, ML clásico (incluye MLOps), híbrida o sin aclarar (dice «IA» sin concretar); vacío si no va de IA | Skills de la oferta y algunas expresiones del título y el extracto |
| `career` | Camino profesional: Arquitecto de IA, Líder de DS, Líder de IA o «Sin camino» | Rol, título, nivel y tipo de IA, juntando lo que dicen las copias de la oferta (`careers.py`) |
| `experience_years`, `experience_band` | Años mínimos pedidos; 0-2, 3-5, 6+ años | Título y extracto |
| `salary_annual`, `salary_band` | Bruto anual en € (punto medio del rango; el mensual ×12); <30k, 30-40k, 40-50k, 50-60k, 60-80k, >80k | Campo de salario |

"Sin dato" significa que el título y el extracto no lo mencionan, no que la oferta no lo tenga:
el extracto es un trozo de la descripción. Las columnas se calculan al analizar, no al descargar,
así que un cambio en los diccionarios se aplica a todas las ofertas ya guardadas.

### Áreas: datos e IA y ciberseguridad

El dashboard de ofertas y el de favoritas estudian cada área por separado
([`areas.py`](src/job_vacancies/areas.py)), porque son mercados distintos y sumarlos los falsearía:

- **Datos e IA**: las ofertas de las búsquedas de "data scientist". Los rankings y las listas son de
  los roles data scientist, ML/AI engineer y data analyst.
- **Ciberseguridad**: los puestos con ese rol en cualquier empresa (analista SOC, consultoría GRC,
  pentesting, security engineer, gestión de identidades...). No entran la seguridad física, la
  prevención de riesgos ni las ventas. La búsqueda trae también otros puestos, que se guardan pero no
  cuentan en ninguna gráfica.
  Incluye los que la juntan con datos o IA (`cyber_data`), como «Data Scientist - Cyber Risk» o «AI
  Security Engineer»: llevan la etiqueta «ciber + datos» en la columna Rol, por la que se puede
  filtrar. Los que tienen un rol de datos también cuentan en datos e IA.

En las gráficas de ciberseguridad no se cuenta la skill «Ciberseguridad», que es el área misma.

### Añadir skills

```bash
invoke skills.suggest      # frases y palabras frecuentes que aún no son skill
invoke skills.add --name "Ciberseguridad" --family Dominio --synonyms "cyber, cybersecurity"
invoke skills.list         # todas, en orden alfabético, con su número de ofertas
```

- Se buscan **palabras completas** sin distinguir mayúsculas, tildes, espacios, guiones ni
  puntuación: "power bi" encuentra "PowerBI" y "Power-BI". Las traducciones y otras formas de
  escribirlo van como sinónimos, y un asterisco vale por cualquier terminación (`statistic*`).
- `skills.add` dice en cuántas ofertas aparece y regenera el dashboard. Si la skill ya existe,
  añade los sinónimos nuevos. Si otra skill ya encuentra ese nombre, avisa y no la añade (salvo
  con `--force`).
- `skills.suggest` solo cuenta repeticiones, sin LLM: la mayoría de lo que propone no son skills,
  y los temas que salen en pocas ofertas no aparecen. Decides tú qué añadir.
- Para borrar o corregir una skill, edita el CSV (los sinónimos van separados por ` | `) y lanza
  `invoke dashboards.build --name jooble`.

## Sector de las empresas

Jooble no dice a qué se dedica cada empresa, así que el proyecto mantiene una tabla propia,
[`reference/companies.csv`](reference/companies.csv), que sí se versiona: solo lleva nombres de
empresa y sectores, no ofertas.

1. **Nombres unificados**: el nombre se pasa a minúsculas, sin tildes y sin forma jurídica ni
   país ("Johnson & Johnson España, S.L." → `johnson & johnson`), y los nombres casi iguales
   (similitud ≥ 90 con `rapidfuzz`) se juntan como alias de la misma empresa.
2. **Sector**, en este orden:
   1. Lista de recruiters y ETT (Hays, Michael Page, Adecco, Randstad...): `Recruiter / ETT`. En
      sus ofertas el sector es el de la consultora, no el del cliente final.
   2. Wikidata: la industria de la empresa (propiedad P452), traducida a los sectores de abajo.
      Solo se acepta si el nombre coincide y la empresa tiene industria, y se guarda su id
      (`wikidata_id`) para poder comprobarlo.
   3. Palabras clave del nombre ("banco", "seguros", "energía"...).
   4. Lo que no encaja queda como `sin clasificar`.
3. **Tus palabras clave** ([`reference/sector_keywords.csv`](reference/sector_keywords.csv))
   mandan sobre todo lo anterior. Sirven también para las empresas que lleguen después:

   ```bash
   invoke sectors.suggest     # empresas sin clasificar, por número de ofertas
   invoke sectors.add --keyword "ebury" --sector "Banca y finanzas"
   invoke sectors.list        # palabras clave en orden alfabético y sectores disponibles
   ```

   Se buscan como palabra completa y solo en el nombre de la empresa ("ing" no está en
   "consulting"); si coinciden varias, gana la más larga. Si borras una del CSV, la empresa vuelve
   a su sector automático en la siguiente recogida.
4. **A mano**, empresa a empresa: en `companies.csv` cambia `sector` y pon `source` = `manual`;
   esas filas no se vuelven a tocar.

Sectores: Recruiter / ETT, Seguridad (física), Ciberseguridad, Seguros, Banca y finanzas, Salud y
farma, Sostenibilidad y medioambiente (con clima, ciencias de la tierra y agricultura), Energía y utilities, Telecomunicaciones, Consultoría y servicios IT, Tecnología y software,
Retail y consumo, Defensa y aeroespacial, Industria y automoción, Transporte y logística, Medios y
entretenimiento, Sector público y educación, Inmobiliaria y construcción, Turismo y hostelería,
Otros (Wikidata da una industria que no encaja) y sin clasificar. Las reglas están en
[`companies.py`](src/job_vacancies/companies.py).

`invoke collect.daily` clasifica solo las empresas nuevas al terminar la descarga (no gasta cuota
de Jooble). Wikidata limita a los clientes rápidos, así que hay una pausa de un segundo por
empresa: la primera clasificación de todas tarda unos minutos y las diarias, segundos. Si Wikidata
falla, se avisa por terminal, se usan solo las palabras clave y la recogida sigue.

## Empresas favoritas

Para elegir las empresas objetivo y estudiarlas aparte, en `empresas_favoritas.html`:

```bash
invoke company.list                     # todas, en orden alfabético, con sus ofertas y su sector
invoke company.list --filter santander  # las que llevan ese texto en el nombre
invoke company.list --favorites         # solo las favoritas
invoke company.favorite "santander"     # marca; si coinciden varias, pregunta cuáles
invoke company.favorite "bilbao vizcaya" --group BBVA   # otro nombre de BBVA
invoke company.unfavorite "santander"   # desmarca
```

- Da igual escribir mayúsculas o tildes. Con `--all` se marcan todas las coincidencias sin preguntar.
- **Al marcar** una empresa se descargan sus vacantes de Madrid, de cualquier puesto, y se regenera
  su dashboard. Después, `collect.daily` pide cada día solo las nuevas.
- **Nombres de una misma empresa:** si las palabras de un nombre están en el otro («Santander» y
  «Banco Santander SA»), se estudian como una sola. Para los demás casos, o para añadir un nombre
  que no sale en `company.list`, usa `--group` con el nombre de la empresa.
- Las empresas de `Recruiter / ETT` no se pueden marcar: no se sabe para quién es el puesto.
- Todo es **privado**: la lista (`data/processed/favorite_companies.csv`), las vacantes
  (`data/raw/jooble/company_ads/`) y el dashboard no se versionan. La lista va fuera de
  `reference/companies.csv`, que es público, así que `collect.companies` no la borra; a cambio, no
  hay copia en GitHub.
- Esas vacantes solo se usan en el estudio de las favoritas, nunca en `ofertas_jooble.html`.

### Cómo se cuentan las vacantes

- Jooble busca por el nombre exacto de la empresa, así que cada nombre gasta una petición al día
  (varias la primera vez, a 100 ofertas por petición). Comparten con `collect.daily` el límite de 50
  por ejecución: si no llega para todas, la siguiente empieza por las que faltan.
- Muchas ofertas son copias de otro portal. Con la misma empresa y el mismo título cuentan como una
  sola vacante, con la fecha más antigua, salvo que pasen 90 días o más.
- Un mes o un año está **completo** si la empresa se ha seguido desde su primer día. De los demás
  solo se conocen las vacantes que seguían abiertas en la primera descarga: salen en gris. No hay
  histórico anterior por empresa en ninguna fuente gratuita que conozcamos.
- Al mirar todos los puestos, un «architect» solo cuenta como puesto de datos si la oferta habla de
  datos (`enrichment.confirm_architects`).
- Algunos portales publican ofertas con el nombre de otra empresa. Si el extracto empieza nombrando a
  una distinta («X is seeking...»), la oferta no cuenta para la favorita (`employers.py`).

## Comandos

```bash
invoke collect.history            # Indeed, Eurostat e INE si puede haber datos nuevos + dashboard
invoke collect.history --force    # descarga aunque no se esperen datos nuevos
invoke collect.daily              # ofertas nuevas de Jooble desde la última ejecución + dashboard
invoke collect.daily --full       # todas las ofertas, ignorando las ejecuciones anteriores
invoke collect.daily --force      # aunque la última ejecución fuera hace menos de una hora
invoke collect.companies          # clasifica las empresas nuevas (ya lo hace collect.daily)
invoke collect.companies --force  # reclasifica todas, salvo las filas manuales
invoke skills.add / list / suggest   # skills propias (ver Añadir skills)
invoke company.list / favorite / unfavorite  # empresas objetivo (ver Empresas favoritas)
invoke sectors.add / list / suggest  # sector por palabra clave (ver Sector de las empresas)
invoke dashboards.build           # regenera los dashboards sin descargar (--name history|jooble|favorites)
invoke dashboards.open            # abre los dashboards en el navegador
invoke dev.all                    # formato, lint, mypy y tests (antes de cada commit)
```

### Descarga incremental de Jooble

Cada ejecución pide solo las ofertas publicadas desde el último snapshot (filtro
`datecreatedfrom`, con un día de solape), descarta las ya guardadas por `id`, se queda con las
1.500 más recientes de cada búsqueda (datos y ciberseguridad) y las añade al snapshot del día (`data/raw/jooble/ads/date=YYYY-MM-DD/`). No
hace falta lanzarla todos los días: si pasan varios, recoge todo lo publicado desde entonces. Los
snapshots se leen juntos con `job_vacancies.storage.load_snapshots`.

### Ofertas remotas del resto de España

Después de Madrid, `collect.daily` busca "data scientist" y "ciberseguridad" con "remoto" y "remote" en
toda España (16 peticiones como máximo) y guarda solo las ofertas de fuera de Madrid que se puedan hacer
en remoto. Jooble no tiene un filtro para eso, así que se deduce del título, el extracto y la
ubicación con las reglas de [`remote.py`](src/job_vacancies/remote.py):

| Ubicación en las tablas | Cuándo |
| --- | --- |
| Remoto España | El puesto es remoto, o la ubicación es «España» o «Teletrabajo» |
| Remoto España (con visitas) | Menciona ir a la oficina de vez en cuando |
| Remoto España (sin confirmar) | Es de una ciudad y solo cita el remoto de pasada, a menudo como beneficio |
| No se guarda | Híbrido, unos días de remoto por semana o remoto solo desde otro país |

Estas ofertas solo salen en las tablas de ofertas por nivel. Las gráficas y las tablas de sectores y
empresas describen el mercado de Madrid, y una muestra filtrada de remotas las sesgaría.

### Ofertas sin empresa y descartadas a mano

Las ofertas **sin nombre de empresa** no salen en ningún dashboard: no se sabe quién contrata y
muchas son copias de otras que sí lo dicen. Para descartar una oferta concreta, añade su `id` (el
número final de su enlace de Jooble, con el signo menos si lo lleva) a
[`reference/excluded_ads.csv`](reference/excluded_ads.csv). En ambos casos la oferta sigue en los
datos descargados, para que las siguientes recogidas la reconozcan y no la traigan de nuevo.

### Salarios por hora, por día o demasiado bajos

- Las ofertas que pagan **por hora** se descartan, al descargar y al leer lo ya guardado.
- Las que publican un importe **por día** o de **menos de 1.000 € al mes** (o su equivalente anual o
  semanal; en un rango cuenta el máximo, y en otra moneda, el importe convertido) se mantienen con
  el salario en blanco. Casi siempre son un beneficio que Jooble toma por salario, como «136 €
  mensuales». El texto original sigue en los datos guardados.

Las reglas están en [`salary_rules.py`](src/job_vacancies/salary_rules.py).

### Salarios en otra moneda

Los salarios en libras, dólares o francos suizos se ven en las tablas en euros junto al original, por
ejemplo «≈ 112.000 €/año (93200 £/año)». No entran en las gráficas ni en las medianas, porque
reflejan el mercado de otro país. `collect.daily` usa el tipo de cambio del
[BCE](https://data.ecb.europa.eu/help/api/data) (gratis y sin clave) del día de publicación de la
oferta, o del último día laborable anterior, y lo guarda por oferta en
`data/raw/jooble/exchange_rates.parquet` para que la conversión no cambie. Un «$» sin más se lee como
dólar estadounidense. Si el BCE no responde, se ve el salario original y se reintenta en la
siguiente ejecución.

### Comprobaciones de seguridad

Ninguna de las dos recogidas se cae por un fallo de red o de cuota: avisan por terminal y siguen.

- **Histórico** (`freshness.py`, `history.py`): cada fuente guarda en `data/raw/<fuente>/_state.json`
  la última comprobación y el último periodo descargado. No se descarga si el siguiente dato no
  puede haber salido todavía (Indeed se actualiza cada semana; Eurostat e INE, un trimestre
  después más unos 70 días de retraso de publicación) ni si se comprobó hace menos de 7 días. Si
  ninguna fuente trae datos nuevos, el dashboard no se regenera.
- **Jooble**: cuenta las peticiones del día en `data/raw/jooble/_quota.json` y se para en 95 de
  las 100 diarias (y en 50 por ejecución). También se para si la API responde 429 o 403 (cuota
  agotada o clave rechazada) o si falla la red, y guarda lo descargado hasta entonces. Una
  ejecución a menos de 60 minutos de la anterior se salta.

`collect.daily`, `collect.companies`, `skills.add`, `sectors.add`, `company.favorite` y
`company.unfavorite` regeneran siempre sus dashboards al terminar, aunque no haya nada nuevo. No abren el navegador: recarga la página para verlo.

## Configuración

Las claves van en `.credentials`, en la raíz (sintaxis `.env`, no se versiona):

```bash
JOOBLE_API_KEY=...          # pídela en https://es.jooble.org/api/about (clave de España)
JOOBLE_HOST=es.jooble.org   # cada clave vale para el sitio de un país
```

Opcional: `JOB_VACANCIES_DATA_DIR` en el entorno para guardar los datos en otro disco.

## Estructura

```
src/job_vacancies/
    config/          rutas del proyecto (data/, dashboards/)
    sources/         un módulo por fuente: indeed, eurostat, ine, jooble, jooble_companies, ecb
    favorites.py     empresas favoritas (lista privada, en data/)
    employers.py     empresa que nombra el texto de la oferta, si no es la publicada
    ads.py           lectura de las ofertas guardadas, ya filtradas
    salary_rules.py  salarios por hora (se descartan) y dudosos (en blanco)
    currency.py      salarios en otra moneda, convertidos a euros para las tablas
    remote.py        qué ofertas de fuera de Madrid son remotas
    enrichment.py    diccionarios y columnas derivadas del texto de las ofertas
    skills.py        diccionario de skills (reference/skills.csv) y sugerencias
    companies.py     nombres de empresa unificados y su sector
    sector_keywords.py  palabras clave del usuario para el sector
    text.py          normalización del texto y búsqueda de sinónimos
    analysis.py      agregaciones: series anuales, estacionalidad, crecimiento, cruces
    freshness.py     ¿puede haber datos nuevos? (estado por fuente)
    history.py       actualización del histórico con las comprobaciones
    visualization/   dashboards HTML (Plotly) y filtros de las tablas (JavaScript propio)
    settings.py      claves leídas de .credentials
    storage.py       parquet y snapshots diarios
    scripts.py       CLI job-vacancies
data/                descargas y estado (no se versiona)
reference/           tablas de referencia editables a mano (companies, skills, sector_keywords,
                     excluded_ads: ofertas descartadas por id, que no salen en ningún dashboard)
dashboards/          dashboards HTML
notebooks/           análisis exploratorios
tasks/               tareas de invoke
tests/               pytest (sin red; las pruebas con descargas reales van con --slow)
```

## Desarrollo

Python `~3.11` con Poetry, ruff, mypy `strict` y pytest. Código en inglés y textos (README,
dashboards) en español. Las convenciones completas están en [`CLAUDE.md`](CLAUDE.md) y lo
pendiente en [`TODO.md`](TODO.md).

```bash
invoke dev.all              # formato, lint, mypy y tests
invoke dev.test --slow      # incluye las descargas reales
```

## Versiones

| Versión | Fecha | Cambios |
| --- | --- | --- |
| 0.12.0 | 2026-12-21 | Caminos profesionales (arquitecto de IA, líder de DS y líder de IA): sección que los compara y columna «Camino» en las tablas; columna «Tipo de IA»; ciberseguridad en un solo grupo, con la etiqueta «ciber + datos» |
| 0.11.0 | 2026-12-21 | Skills de IA generativa y de gestión, con gráficas que comparan las ofertas con gestión y sin gestión; tabla «Industria y medioambiente»; sector «Sostenibilidad y medioambiente», y más puestos de IA (especialistas, coordinadores, consultores y arquitectos) |
| 0.10.3 | 2026-12-21 | Etiqueta «Entrenar IA» y casilla para ocultar esas ofertas en las tablas (`reference/ai_training.csv`) |
| 0.10.2 | 2026-12-21 | Sector para 442 empresas que no lo tenían y unión de 28 nombres repetidos |
| 0.10.1 | 2026-12-21 | Tabla con las ofertas de ciberseguridad relacionadas con datos al final del dashboard de ofertas |
| 0.10.0 | 2026-12-21 | Área de ciberseguridad (rol, búsqueda en Jooble y skills propias) y grupo de puestos que la juntan con datos e IA, separados de datos e IA en los dashboards |
| 0.9.5 | 2026-12-21 | Sector nuevo «Ciberseguridad», separado de «Seguridad», que queda solo para la física |
| 0.9.4 | 2026-12-21 | Sector nuevo «Seguridad» (alarmas, vigilancia y transporte de fondos), que antes caía en «Otros» o en «Seguros»; el resto de empresas de «Otros» pasa a un sector concreto cuando lo tiene |
| 0.9.3 | 2026-12-21 | Las ofertas sin nombre de empresa dejan de salir en los dashboards, y se puede descartar una oferta concreta en `reference/excluded_ads.csv` |
| 0.9.2 | 2026-12-17 | Roles más fiables: «Data & Analytics» como nombre del equipo ya no cuenta como data analyst, roles nuevos «business analyst» y «gestión de proyectos», y un data analyst que usa Power BI deja de contar como BI; en las favoritas se descartan las ofertas cuyo texto nombra a otra empresa |
| 0.9.1 | 2026-12-17 | Empresas favoritas: los porcentajes de puestos y niveles se calculan solo sobre las vacantes de tus roles |
| 0.9.0 | 2026-12-16 | Empresas favoritas (`invoke company.list / favorite / unfavorite`): lista privada, descarga de todas sus vacantes en Madrid y dashboard propio con sus ofertas, cuándo contratan y una comparación entre ellas; «Ingeniero/a Industrial» ya no cuenta como ML/AI engineer |
| 0.8.3 | 2026-12-15 | Se descartan las ofertas pagadas por hora y quedan sin salario las que publican un importe por día o de menos de 1.000 € al mes; las ofertas junior ya no se listan en las tablas por nivel |
| 0.8.2 | 2026-12-15 | Tablas de ofertas: los salarios en otra moneda se muestran también en euros, con el cambio del BCE del día de publicación, y siguen fuera de las gráficas |
| 0.8.1 | 2026-12-15 | Gráficas de salario con cajas y un punto por oferta: mínimos, puntos medios y máximos por rol y skill, y máximos por sector; las tareas que cambian datos o diccionarios regeneran siempre el dashboard de Jooble |
| 0.8.0 | 2026-12-15 | `collect.daily` busca también ofertas remotas del resto de España (hasta 10 peticiones más), que salen en las tablas de ofertas con la columna «Ubicación»; gráficas de salario con mínimo, punto medio y máximo, todos los roles y sectores y marca de muestra baja; se quita «Experiencia pedida por nivel» |
| 0.7.0 | 2026-12-15 | Dashboard de Jooble: los data analyst cuentan en sectores, empresas y ofertas por nivel, y ese rol deja fuera a analistas programadores, funcionales, de sistemas y de reporting financiero; sector «Defensa y aeroespacial» |
| 0.6.0 | 2026-12-15 | Dashboard de Jooble: filtros en las cabeceras de las tablas (casillas, buscador y combinación entre columnas), columna Sector en lugar de Modalidad en las ofertas por nivel y gráfica de ofertas por sector |
| 0.5.0 | 2026-12-15 | Skills en `reference/skills.csv` y sectores por palabra clave en `reference/sector_keywords.csv`, ampliables con `invoke skills.add / list / suggest` e `invoke sectors.add / list / suggest`; familia de skills «Dominio» y skill «Ciberseguridad» |
| 0.4.1 | 2026-12-15 | Dashboard de Jooble: las tablas de ofertas por nivel muestran las 10 más recientes y el resto con scroll |
| 0.4.0 | 2026-12-15 | Dashboard de Jooble: sectores y empresas con las ofertas de ciencia de datos e IA de cualquier nivel, desglosadas por nivel, y todas las ofertas en una tabla por nivel; el nivel se busca también en el extracto y se añade «medio» |
| 0.3.1 | 2026-12-14 | Dashboard de Jooble: cruce sector vs salario |
| 0.3.0 | 2026-12-14 | Sector de las empresas: nombres unificados (`rapidfuzz`) y sector por lista de recruiters, Wikidata y palabras clave en `reference/companies.csv`; tabla de sectores y columna Sector en el dashboard de Jooble; `invoke collect.companies` |
| 0.2.3 | 2026-12-14 | Dashboard de Jooble: tabla de empresas por ofertas senior, lead o principal (10 visibles y el resto con scroll) en lugar de la gráfica |
| 0.2.2 | 2026-12-14 | Dashboard de Jooble: la gráfica de empresas muestra todas las que tienen 2 o más ofertas senior, lead o principal, en lugar del top 15 |
| 0.2.1 | 2026-12-14 | Dashboard de Jooble: se quita el cruce seniority vs salario |
| 0.2.0 | 2026-12-14 | Columnas derivadas del texto de las ofertas (rol, seniority, modalidad, skills, experiencia, salario anual y bandas), cruces en el dashboard de Jooble con contador de datos y leyenda de la taxonomía, README ampliado |
| 0.1.0 | 2026-12-14 | Estructura inicial; fuentes Indeed, Eurostat, INE y Jooble; dashboards histórico y de ofertas por separado; comprobaciones de frescura y de cuota |
