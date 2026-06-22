@echo off
:: ============================================================
:: PZ-ADMIN BOT — Iniciador para Windows
:: Doble clic para arrancar el bot
:: ============================================================
title PZ-Admin Bot - Project Zomboid

:: ── Colores (requiere Windows 10+)
color 0A

echo.
echo  ████████╗██████╗      █████╗ ██████╗ ███╗   ███╗██╗███╗   ██╗
echo  ██╔═════╝╚════██╗    ██╔══██╗██╔══██╗████╗ ████║██║████╗  ██║
echo  ██████╗   █████╔╝    ███████║██║  ██║██╔████╔██║██║██╔██╗ ██║
echo  ██╔═══╝   ╚═══██╗    ██╔══██║██║  ██║██║╚██╔╝██║██║██║╚██╗██║
echo  ██║      ██████╔╝    ██║  ██║██████╔╝██║ ╚═╝ ██║██║██║ ╚████║
echo  ╚═╝      ╚═════╝     ╚═╝  ╚═╝╚═════╝ ╚═╝     ╚═╝╚═╝╚═╝  ╚═══╝
echo.
echo  Bot de administracion para servidor Project Zomboid
echo  ════════════════════════════════════════════════════
echo.

:: ── Verificar que Python esta instalado
python --version >nul 2>&1
if errorlevel 1 (
    echo  [ERROR] Python no encontrado.
    echo  Descargalo desde: https://www.python.org/downloads/
    echo  Asegurate de marcar "Add Python to PATH" durante la instalacion.
    pause
    exit /b 1
)

echo  [OK] Python detectado.

:: ── Cambiar al directorio del script
cd /d "%~dp0"

:: ── Crear config.yaml si no existe
if not exist "config.yaml" (
    echo  [INFO] config.yaml no encontrado, creando desde plantilla...
    if exist "config.yaml.example" (
        copy "config.yaml.example" "config.yaml" >nul
        echo  [AVISO] config.yaml creado. DEBES editarlo antes de continuar.
        echo.
        echo  Abre config.yaml con el Bloc de Notas y completa:
        echo    - discord.token
        echo    - discord.guild_id
        echo    - discord.admin_role_id
        echo    - discord.main_admin_discord_id
        echo    - discord.faction_leader_role_id
        echo    - pz_server.host / rcon_host / rcon_password
        echo    - Todos los IDs de canales en channels.*
        echo.
        start notepad.exe config.yaml
        pause
        exit /b 0
    ) else (
        echo  [ERROR] No se encontro config.yaml ni config.yaml.example.
        pause
        exit /b 1
    )
)

:: ── Crear entorno virtual si no existe
if not exist "venv\" (
    echo  [INFO] Creando entorno virtual de Python...
    python -m venv venv
    if errorlevel 1 (
        echo  [ERROR] Fallo al crear el entorno virtual.
        pause
        exit /b 1
    )
    echo  [OK] Entorno virtual creado.
)

:: ── Activar entorno virtual
echo  [INFO] Activando entorno virtual...
call venv\Scripts\activate.bat

:: ── Instalar/actualizar dependencias
echo  [INFO] Verificando dependencias (puede tardar la primera vez)...
pip install -r requirements.txt --quiet --upgrade
if errorlevel 1 (
    echo  [ERROR] Fallo al instalar dependencias.
    pause
    exit /b 1
)
echo  [OK] Dependencias listas.

:: ── Crear directorio de logs si no existe
if not exist "logs\" mkdir logs

:: ── Iniciar el bot
echo.
echo  ════════════════════════════════════════════════════
echo  [OK] Iniciando PZ-Admin Bot...
echo  [INFO] Para detenerlo presiona Ctrl+C
echo  ════════════════════════════════════════════════════
echo.

:inicio
python -m bot.main
set EXIT_CODE=%errorlevel%

if %EXIT_CODE% equ 0 (
    echo.
    echo  [INFO] Bot detenido limpiamente.
    goto fin
)

echo.
echo  [AVISO] El bot se cerro con codigo %EXIT_CODE%.
echo  Reiniciando en 10 segundos... (Ctrl+C para cancelar)
timeout /t 10 /nobreak >nul
goto inicio

:fin
echo.
echo  [OK] PZ-Admin Bot finalizado.
pause
