@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo ============================================
echo DIS Odontologico - Agendas y Sillones 1.2
echo ============================================
echo.
if exist "C:\Annularity\dis-odontologico\backend\.venv\Scripts\python.exe" (
  "C:\Annularity\dis-odontologico\backend\.venv\Scripts\python.exe" "INSTALAR_AGENDAS_1_2.py"
) else (
  py -3 "INSTALAR_AGENDAS_1_2.py"
  if errorlevel 9009 python "INSTALAR_AGENDAS_1_2.py"
)
set "INSTALAR_EXIT_CODE=%ERRORLEVEL%"
echo.
if not "%INSTALAR_EXIT_CODE%"=="0" (
  echo La instalacion no termino correctamente. Revisa el error anterior.
) else (
  echo Instalacion terminada. Revisa las pruebas Django y React.
)
pause
exit /b %INSTALAR_EXIT_CODE%
