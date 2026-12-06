# ¿Cuánto reciben nuestras autoridades? · Chile

Sitio estático (GitHub Pages) con las dietas y remuneraciones de parlamentarios, ministros, subsecretarios, gobernadores regionales, delegados presidenciales, SEREMIs, consejeros regionales, alcaldes y concejales de Chile, con enlace a la fuente oficial de cada dato.

Sitio: https://magatotoad.github.io/sueldos-autoridades/

## Qué datos usa

| Dato | Fuente | Actualización |
|---|---|---|
| Diputados y militancia | API de datos abiertos de la Cámara (`opendata.camara.cl`) | Automática, día 15 de cada mes (GitHub Actions) |
| Senadores, circunscripción y partido | `data/senadores.json`, copiado de senado.cl | A mano, si cambia la composición |
| Dieta vigente | senado.cl/transparencia/dietas (constante `DIETA` en `scripts/actualizar.py`) | A mano, si cambia el monto |
| Asignaciones parlamentarias (personal, asesorías, gastos operacionales) | Consejo Resolutivo de Asignaciones Parlamentarias (constante `ASIGNACIONES` en `scripts/actualizar.py`) | A mano, cuando el Consejo fija nuevos montos |
| Dieta líquida aproximada | Cálculo con AFP, salud (tope 90 UF) e impuesto único del SII (constante `LIQUIDO` en `scripts/actualizar.py`) | A mano, una vez al año |
| Partido de alcaldes y concejales | Resultados 2024 del Servel (reportes públicos), guardados en `data/servel_electos_2024.json` por `scripts/partidos_locales.py` | Una vez; se cruzan cada mes con los datos del CPLT |
| Alcaldes, concejales y consejeros regionales | Datos abiertos del Portal de Transparencia (CPLT): `TA_PersonalPlanta.csv` y `TA_Otras_autoridades.csv`, procesados por `scripts/autoridades_locales.py` | Automática, día 15 de cada mes |
| Ministros, subsecretarios, SEREMIs, delegados presidenciales y gobernadores regionales | Mismo archivo `TA_PersonalPlanta.csv`, en la misma lectura; la clasificación de cargos está en `scripts/gobierno.py` (excluye subrogantes, asesores y jefes de gabinete). Escribe `data/gobierno.json` y `data/regionales.json` | Automática, día 15 de cada mes |

El Senado y la Cámara rechazan las consultas automáticas a sus páginas de transparencia, así que el gasto real de cada parlamentario no se copia: se muestran los montos máximos de asignaciones que fija el Consejo Resolutivo y se enlaza a la ficha oficial. Se incorporarán cuando se obtengan en formato de datos abiertos (solicitud por Ley N° 20.285).

## Actualización

- **Automática:** `.github/workflows/actualizar.yml` corre el día 15 de cada mes. También se puede lanzar en *Actions → Actualizar datos → Run workflow*.
- **Cambio de dieta:** editar `DIETA` en `scripts/actualizar.py` y lanzar el workflow.
- **Cambio de senadores:** editar `data/senadores.json` y lanzar el workflow.
- **Revisar la clasificación de cargos de gobierno:** *Actions → Explorar cargos de gobierno → Run workflow* deja en la rama `diagnostico` un informe con los textos de cargo aceptados y descartados (`herramientas/explorar_gobierno.py`).
