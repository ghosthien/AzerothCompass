@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
title AzerothCompass - Modo Bandeja del Sistema
cd /d "%~dp0"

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
        echo Opcion rapida ^(Windows 10/11^): winget install -e --id Python.Python.3.12
        echo O descargalo desde https://www.python.org/downloads/ y marca "Add Python to PATH".
        echo.
        where winget >nul 2>nul
        if %errorlevel%==0 (
            set /p INSTALL_PY="Quieres intentar instalar Python 3.12 automaticamente ahora? (S/N): "
            if /I "!INSTALL_PY!"=="S" (
                winget install -e --id Python.Python.3.12
                echo.
                echo Si Python se instalo correctamente, cierra esta ventana y vuelve a abrir iniciar_bandeja_windows.bat.
                pause
                exit /b 0
            )
        )
        start "" "https://www.python.org/downloads/"
        pause
        exit /b 1
    )
)

if not exist ".venv\Scripts\pythonw.exe" (
    echo [1/2] Creando entorno virtual local ^(.venv^)...
    %PYTHON_CMD% -m venv .venv
    if %errorlevel% neq 0 (
        echo [ERROR] No se pudo crear el entorno virtual.
        pause
        exit /b 1
    )
    echo [2/2] Instalando dependencias ^(aiohttp, qrcode, Pillow, mss, pystray^)...
    ".venv\Scripts\pip.exe" install -r bridge\requirements.txt
    if %errorlevel% neq 0 (
        echo [ERROR] Fallo la instalacion de dependencias.
        pause
        exit /b 1
    )
) else (
    ".venv\Scripts\python.exe" -c "import pystray" >nul 2>nul
    if %errorlevel% neq 0 (
        echo [ACTUALIZACION] Instalando modulo de bandeja del sistema ^(pystray^)...
        ".venv\Scripts\pip.exe" install -r bridge\requirements.txt
    )
)

if not exist "webapp\maps\1411.webp" (
    echo [MAPAS] Generando automaticamente los mapas de WoW: Forever desde tu instalacion local...
    ".venv\Scripts\python.exe" bridge\casc_extractor.py --only-missing
    echo.
)

start "" ".venv\Scripts\pythonw.exe" "bridge\tray_app.py" --open-qr %*
exit /b 0
