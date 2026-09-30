@echo off
REM Cierre diario de Benefit: ETL (KPIs + scoring) y respaldo de la base.
REM Programar con el Programador de tareas de Windows (ver README, seccion 7).
cd /d "%~dp0.."
set PY=python
if exist ".venv\Scripts\python.exe" set PY="%CD%\.venv\Scripts\python.exe"

echo [%date% %time%] Ejecutando ETL...
pushd etl
%PY% -m pipeline.main
popd

echo [%date% %time%] Ejecutando respaldo...
%PY% scripts\backup.py
