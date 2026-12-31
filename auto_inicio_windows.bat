@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
title AzerothCompass - Inicio Automatico con Windows
cd /d "%~dp0"

set "STARTUP_DIR=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "VBS_FILE=%STARTUP_DIR%\AzerothCompassBridge.vbs"
set "APP_DIR=%~dp0"
if "%APP_DIR:~-1%"=="\" set "APP_DIR=%APP_DIR:~0,-1%"

echo ============================================================
echo   AZEROTHCOMPASS - INICIO AUTOMATICO CON WINDOWS (OPCIONAL)
echo ============================================================
echo.

if exist "%VBS_FILE%" (
    del /f /q "%VBS_FILE%"
    echo [OK] Inicio automatico DESACTIVADO.
    echo      Se elimino el acceso directo de tu carpeta Inicio de Windows.
    echo      Cuando quieras usar el mapa, abre iniciar_windows.bat manualmente.
    echo.
    pause
    exit /b 0
)

if not exist "%APP_DIR%\.venv\Scripts\pythonw.exe" (
    echo [AVISO] Primero ejecuta iniciar_windows.bat UNA vez para crear el entorno
    echo         local (.venv) y extraer los mapas de WoW: Forever.
    echo         Despues vuelve a abrir este archivo para activar el inicio automatico.
    echo.
    pause
    exit /b 1
)

(
    echo Set fso = CreateObject^("Scripting.FileSystemObject"^)
    echo Set sh = CreateObject^("WScript.Shell"^)
    echo sh.CurrentDirectory = "%APP_DIR%"
    echo sh.Run """%APP_DIR%\.venv\Scripts\pythonw.exe"" ""%APP_DIR%\bridge\bridge.py""", 0, False
) > "%VBS_FILE%"

if exist "%VBS_FILE%" (
    echo [OK] Inicio automatico ACTIVADO correctamente!
    echo.
    echo Que hace exactamente:
    echo   - Crea un lanzador liviano en tu carpeta Inicio de Windows:
    echo     %VBS_FILE%
    echo   - Al encender tu PC, el puente local de AzerothCompass arranca solo
    echo     en segundo plano (sin ventana negra), listo para abrir en tu iPad/celular.
    echo   - No modifica el Registro de Windows ni requiere permisos de administrador.
    echo.
    echo Para DESACTIVARLO en cualquier momento, vuelve a hacer doble clic en
    echo este mismo archivo (auto_inicio_windows.bat).
) else (
    echo [ERROR] No se pudo crear el archivo de inicio automatico.
)
echo.
pause
