@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Python .venv tidak ditemukan. Periksa instalasi ETL. 1>&2
    popd
    exit /b 1
)
".venv\Scripts\python.exe" -X utf8 scheduled_etl.py %*
set "result=%errorlevel%"
popd
exit /b %result%
