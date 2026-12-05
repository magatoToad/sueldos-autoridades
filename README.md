# Dietas y asignaciones parlamentarias · Chile

Sitio estático (GitHub Pages) que muestra la dieta, los gastos operacionales y el personal de apoyo de los diputados y senadores de Chile, con datos oficiales de transparencia activa.

## Cómo se actualiza (a mano, una vez al mes)

Los sitios del Senado y de la Cámara rechazan las consultas que vienen desde los servidores de GitHub, así que la actualización se corre desde un PC en Chile.

**Preparación (una sola vez):** instalar [Python](https://www.python.org/downloads/) (marcar *Add python.exe to PATH*) y [Git](https://git-scm.com/download/win), y luego:

```
git clone https://github.com/magatoToad/sueldos-autoridades
```

**Cada mes (desde el día 15):** doble clic en `actualizar.bat`. El script:

1. `scripts/actualizar.py` descarga los datos de:
   - Senado: API pública de transparencia (`web-back.senado.cl/api/transparency`): dietas y gastos operacionales.
   - Cámara: páginas de transparencia de `camara.cl` (gastos operacionales y personal de apoyo de cada diputado) y `opendata.camara.cl` (militancia).
2. Valida que los datos estén completos; si no, se detiene y no se publica nada.
3. Escribe `data/parlamentarios.json`, `data/meta.json` y una copia mensual en `data/historico/`.
4. Hace commit y push, y GitHub Pages vuelve a publicar el sitio en 1 o 2 minutos.

En Linux o macOS: `pip install -r scripts/requirements.txt && python scripts/actualizar.py`, y luego `git add data && git commit -m "Datos" && git push`.

Todo funciona con el plan gratuito de GitHub (repositorio público).

## Próximas etapas

- Personal de apoyo y asesorías externas del Senado.
- Ministros, subsecretarios y otras autoridades (Portal de Transparencia).
- Gráficos de evolución usando `data/historico/`.
