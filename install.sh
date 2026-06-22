#!/bin/bash
# =============================================================================
# Script de instalación de PZ-Admin para Raspberry Pi (Linux)
# =============================================================================

# Colores para salida
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # Sin color

echo -e "${GREEN}=============================================================================${NC}"
echo -e "${GREEN}             Instalando PZ-Admin — Centro de Administración PZ RP            ${NC}"
echo -e "${GREEN}=============================================================================${NC}"

# 1. Verificar si es Linux
if [[ "$OSTYPE" != "linux-gnu"* ]]; then
    echo -e "${RED}[ERROR] Este script está diseñado para ejecutarse en Linux (Raspberry Pi OS / Debian).${NC}"
    exit 1
fi

# 2. Actualizar paquetes e instalar dependencias del sistema
echo -e "\n${YELLOW}[1/5] Actualizando repositorios e instalando dependencias del sistema...${NC}"
sudo apt update
sudo apt install -y python3 python3-pip python3-venv git

# 3. Crear entorno virtual de Python
echo -e "\n${YELLOW}[2/5] Creando entorno virtual de Python (venv)...${NC}"
python3 -m venv venv
source venv/bin/activate

# 4. Instalar librerías de Python
echo -e "\n${YELLOW}[3/5] Instalandos dependencias de Python desde requirements.txt...${NC}"
pip install --upgrade pip
pip install -r requirements.txt

# 5. Crear estructura de carpetas necesarias
echo -e "\n${YELLOW}[4/5] Creando directorios de almacenamiento de logs y base de datos...${NC}"
mkdir -p data logs

# 6. Configurar servicio systemd
echo -e "\n${YELLOW}[5/5] Configurando el servicio de autoinicio del bot (systemd)...${NC}"
SERVICE_FILE="/etc/systemd/system/pzadmin.service"
WORKING_DIR=$(pwd)

sudo bash -c "cat <<EOF > $SERVICE_FILE
[Unit]
Description=PZ-Admin Bot para Project Zomboid RP
After=network.target

[Service]
Type=simple
User=$USER
WorkingDirectory=$WORKING_DIR
ExecStart=$WORKING_DIR/venv/bin/python -m bot.main
Restart=on-failure
RestartSec=10
StandardOutput=syslog
StandardError=syslog
SyslogIdentifier=pzadmin

[Install]
WantedBy=multi-user.target
EOF"

# Recargar daemon de systemd
sudo systemctl daemon-reload

echo -e "\n${GREEN}=============================================================================${NC}"
echo -e "${GREEN}                    ¡Instalación base completada con éxito!                 ${NC}"
echo -e "${GREEN}=============================================================================${NC}"
echo -e "\nSigue estos pasos para finalizar la configuración:"
echo -e "  1. Configura el archivo ${YELLOW}config.yaml${NC} con tus credenciales e IPs."
echo -e "     Puedes editarlo usando: ${GREEN}nano config.yaml${NC}"
echo -e "  2. Habilita e inicia el bot para que corra en segundo plano permanentemente:"
echo -e "     ${GREEN}sudo systemctl enable pzadmin.service${NC}"
echo -e "     ${GREEN}sudo systemctl start pzadmin.service${NC}"
echo -e "  3. Para ver los logs del bot en tiempo real:"
echo -e "     ${GREEN}sudo journalctl -u pzadmin.service -f${NC}"
echo -e "============================================================================="
