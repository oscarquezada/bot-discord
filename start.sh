#!/bin/bash
# =============================================================================
# PZ-Admin — Script Ejecutable de Arranque
# =============================================================================

# Colores para salida
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${GREEN}Iniciando PZ-Admin...${NC}"

# Verificar si existe el directorio del entorno virtual
if [ ! -d "venv" ]; then
    echo -e "${YELLOW}[ADVERTENCIA] No se encontró la carpeta 'venv'. Ejecutando instalación inicial...${NC}"
    if [ -f "install.sh" ]; then
        chmod +x install.sh
        ./install.sh
    else
        echo -e "${RED}[ERROR] No se encontró 'install.sh'. Crea el entorno virtual manualmente.${NC}"
        exit 1
    fi
fi

# Activar el entorno virtual y lanzar el bot
echo -e "${GREEN}Lanzando bot de Discord...${NC}"
source venv/bin/activate
python -m bot.main
