# Dietas y asignaciones parlamentarias · Chile

Sitio estático (GitHub Pages) que muestra la dieta, los gastos operacionales y el personal de apoyo de los diputados y senadores de Chile, con datos oficiales de transparencia activa.

## Cómo se actualiza

El workflow `.github/workflows/actualizar.yml` corre el día 15 de cada mes (y a mano desde *Actions → Actualizar datos → Run workflow*):

1. `scripts/actualizar.py` descarga los datos de:
   - Senado: API pública de transparencia (`web-back.senado.cl/api/transparency`): dietas y gastos operacionales.
   - Cámara: páginas de transparencia de `camara.cl` (gastos operacionales y personal de apoyo de cada diputado) y `opendata.camara.cl` (militancia).
2. Valida que los datos estén completos; si no, el workflow falla y no se publica nada.
3. Escribe `data/parlamentarios.json`, `data/meta.json` y una copia mensual en `data/historico/`.
4. Hace commit y GitHub Pages vuelve a publicar el sitio.

Todo funciona con el plan gratuito de GitHub (repositorio público).

## Próximas etapas

- Personal de apoyo y asesorías externas del Senado.
- Ministros, subsecretarios y otras autoridades (Portal de Transparencia).
- Gráficos de evolución usando `data/historico/`.
