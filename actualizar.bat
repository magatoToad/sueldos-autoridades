@echo off
REM Actualiza los datos y los publica en GitHub Pages.
cd /d "%~dp0"
git pull --quiet
if not exist .venv (
  python -m venv .venv
)
call .venv\Scripts\activate.bat
pip install --quiet -r scripts\requirements.txt
python scripts\actualizar.py
if errorlevel 1 (
  echo.
  echo La actualizacion fallo. No se publico nada.
  pause
  exit /b 1
)
git add data
git commit -m "Datos actualizados %date%"
git push
echo.
echo Listo. El sitio se actualiza en 1 o 2 minutos.
pause
