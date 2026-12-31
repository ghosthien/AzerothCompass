@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
title AzerothCompass - Puente Local
cd /d "%~dp0"

echo ============================================================
echo   AZEROTHCOMPASS v1.0.0 - INICIANDO PUENTE LOCAL (WoW Forever)
echo ============================================================
echo.

where py >nul 2>nul
if %errorlevel%==0 (
    set PYTHON_CMD=py -3
) else (
    where python >nul 2>nul
    if %errorlevel%==0 (
        set PYTHON_CMD=python
    ) else (
        echo [ERROR] No se encontro Python 3.10+ instalado en este PC.
        echo.
        echo AzerothCompass necesita Python 3 para ejecutar el puente local.
        echo Opcion rapida ^(Windows 10/11^): instala automaticamente con winget:
        echo   winget install Python.Python.3.12
        echo.
        echo O descargalo desde https://www.python.org/downloads/ y marca "Add Python to PATH".
        echo.
        where winget >nul 2>nul
        if %errorlevel%==0 (
            set /p INSTALL_PY="Quieres intentar instalar Python 3.12 automaticamente ahora? (S/N): "
            if /I "!INSTALL_PY!"=="S" (
                winget install -e --id Python.Python.3.12
                echo.
                echo Si Python se instalo correctamente, cierra esta ventana y vuelve a abrir iniciar_windows.bat.
                pause
                exit /b 0
            )
        )
        start "" "https://www.python.org/downloads/"
        pause
        exit /b 1
    )
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/2] Creando entorno virtual local ^(.venv^)...
    %PYTHON_CMD% -m venv .venv
    if %errorlevel% neq 0 (
        echo [ERROR] No se pudo crear el entorno virtual.
        pause
        exit /b 1
    )
    echo [2/2] Instalando dependencias ^(aiohttp, qrcode, Pillow, mss^)...
    ".venv\Scripts\pip.exe" install -r bridge\requirements.txt
    if %errorlevel% neq 0 (
        echo [ERROR] Fallo la instalacion de dependencias.
        pause
        exit /b 1
    )
)

set OPEN_QR_FLAG=--open-qr

:RUN_BRIDGE
if not exist "webapp\maps\1411.webp" (
    echo [MAPAS] Generando automaticamente los mapas de WoW: Forever desde tu instalacion local...
    ".venv\Scripts\python.exe" bridge\casc_extractor.py --only-missing
    echo.
)

echo.
echo Iniciando servidor puente AzerothCompass con auto-reinicio... ^(Presiona Ctrl+C para detener^)
echo.
".venv\Scripts\python.exe" -u bridge\bridge.py %OPEN_QR_FLAG% %*
set OPEN_QR_FLAG=
set EXIT_CODE=%errorlevel%
if %EXIT_CODE%==0 goto END
if %EXIT_CODE%==-1073741510 goto END
echo.
echo [SUPERVISOR] El puente se detuvo inesperadamente ^(codigo %EXIT_CODE%^). Reiniciando en 3 s...
timeout /t 3 /nobreak >nul
goto RUN_BRIDGE

:END
echo Puente detenido correctamente.
pause
