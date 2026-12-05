# Dietas parlamentarias · Chile

Sitio estático (GitHub Pages) con la dieta de los 155 diputados y 50 senadores de Chile y enlaces directos a la ficha oficial de transparencia de cada uno (gastos operacionales, personal de apoyo y asesorías).

Sitio: https://magatotoad.github.io/sueldos-autoridades/

## Qué datos usa

| Dato | Fuente | Actualización |
|---|---|---|
| Diputados y militancia | API de datos abiertos de la Cámara (`opendata.camara.cl`) | Automática, día 15 de cada mes (GitHub Actions) |
| Senadores, circunscripción y partido | `data/senadores.json`, copiado de senado.cl | A mano, si cambia la composición |
| Dieta vigente | senado.cl/transparencia/dietas (constante `DIETA` en `scripts/actualizar.py`) | A mano, si cambia el monto |

El Senado y la Cámara rechazan las consultas automáticas a sus páginas de transparencia, así que los montos de asignaciones no se copian: se enlaza a la ficha oficial. Se incorporarán cuando se obtengan en formato de datos abiertos (solicitud por Ley N° 20.285).

## Actualización

- **Automática:** `.github/workflows/actualizar.yml` corre el día 15 de cada mes. También se puede lanzar en *Actions → Actualizar datos → Run workflow*.
- **Cambio de dieta:** editar `DIETA` en `scripts/actualizar.py` y lanzar el workflow.
- **Cambio de senadores:** editar `data/senadores.json` y lanzar el workflow.
