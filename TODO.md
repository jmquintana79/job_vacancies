# TODO

Tareas pendientes. Cada una se elimina de esta lista cuando se termina.

## Jooble: condiciones de uso y estabilidad de la paginación

Preguntar a Jooble si se pueden guardar las ofertas para análisis personal. Además, el total que
devuelve la API cambia entre páginas de la misma búsqueda (752, 650, 541, 732): una descarga
completa puede saltarse ofertas, que se recuperan en la siguiente ejecución gracias al solape.

## Parsear el salario

El salario viene en texto libre ("de 40000 a 45000 €/año", "de 5000 a 5500 €/mensuales") y solo
en ~14 % de las ofertas. Convertirlo a mínimo y máximo anual en euros.

## InfoJobs

Comprobar si developer.infojobs.net acepta apps nuevas. Si es así, añadir `sources/infojobs.py`
con búsqueda por provincia de Madrid.

## Dashboard: más análisis de Jooble

Cuando haya varias semanas de ofertas: evolución mensual de las ofertas de data scientist,
estacionalidad por mes y día de la semana, salarios por nivel y empresas que más contratan.
