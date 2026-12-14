# TODO

Tareas pendientes. Cada una se elimina de esta lista cuando se termina.

## Jooble: condiciones de uso y estabilidad de la paginación

Preguntar a Jooble si se pueden guardar las ofertas para análisis personal. Además, el total que
devuelve la API cambia entre páginas de la misma búsqueda (752, 650, 541, 732): una descarga
completa puede saltarse ofertas, que se recuperan en la siguiente ejecución gracias al solape.

## InfoJobs

Comprobar si developer.infojobs.net acepta apps nuevas. Si es así, añadir `sources/infojobs.py`
con búsqueda por provincia de Madrid.

## Dashboard: más análisis de Jooble

Cuando haya varias semanas de ofertas: evolución mensual de las ofertas de data scientist y
estacionalidad por mes y día de la semana. Revisar entonces los diccionarios de `enrichment.py`
con las ofertas que quedan en "otros" o "sin dato".
