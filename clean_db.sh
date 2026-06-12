#!/bin/bash

# Setup Colors for premium terminal output
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0;37m' # Normal Text

echo -e "${BLUE}==================================================================${NC}"
echo -e "${BLUE}        AUXILIO.AI — LIMPIADOR DE BASE DE DATOS DE PRODUCCION     ${NC}"
echo -e "${BLUE}==================================================================${NC}"

# Find absolute script directory
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$DIR"

# 1. Ask user if they want to clean local SQLite database or production Cloud SQL
echo -e "Seleccione la base de datos a limpiar:"
echo -e "1) Desarrollo Local (SQLite - emergencias.db)"
echo -e "2) Producción en Google Cloud SQL (PostgreSQL - emergencias_prod)"
read -p "Opción [1-2]: " DB_OPTION

if [ "$DB_OPTION" == "1" ]; then
    echo -e "${YELLOW}[!] Limpiando Base de Datos Local...${NC}"
    export DATABASE_URL="sqlite+aiosqlite:///./emergencias.db"
    
    if [ -f ".venv/bin/python" ]; then
        .venv/bin/python clean_db.py
    else
        python3 clean_db.py
    fi

elif [ "$DB_OPTION" == "2" ]; then
    echo -e "${YELLOW}[!] Conectando a Google Cloud SQL en producción...${NC}"
    
    # Check if gcloud is authenticated
    ACTIVE_ACCOUNT=$(gcloud config get-value account 2>/dev/null)
    if [ -z "$ACTIVE_ACCOUNT" ]; then
        echo -e "${RED}[✘] No hay una cuenta activa de gcloud. Ejecute 'gcloud auth login' primero.${NC}"
        exit 1
    fi
    echo -e "${GREEN}[✔] Cuenta de gcloud detectada: $ACTIVE_ACCOUNT${NC}"
    
    # Check if Cloud SQL Auth Proxy is installed, if not download it
    PROXY_BIN="./cloud-sql-proxy"
    if [ ! -f "$PROXY_BIN" ]; then
        echo -e "${YELLOW}[i] Descargando Google Cloud SQL Auth Proxy...${NC}"
        curl -L -o cloud-sql-proxy https://storage.googleapis.com/cloud-sql-connectors/cloud-sql-proxy/v2.11.0/cloud-sql-proxy.linux.amd64
        chmod +x cloud-sql-proxy
        if [ $? -eq 0 ]; then
            echo -e "${GREEN}[✔] Cloud SQL Auth Proxy descargado con éxito.${NC}"
        else
            echo -e "${RED}[✘] Error al descargar Cloud SQL Auth Proxy.${NC}"
            exit 1
        fi
    fi
    
    # Launch Proxy in the background on port 5433 to avoid local conflicts
    echo -e "${BLUE}[i] Iniciando Cloud SQL Auth Proxy en segundo plano (Puerto 5433)...${NC}"
    $PROXY_BIN si2-uagrm:us-central1:emergencias-db-instance --port 5433 &
    PROXY_PID=$!
    
    # Give the proxy a few seconds to start up
    sleep 3
    
    # Set the DATABASE_URL to use the proxy port
    export DATABASE_URL="postgresql+asyncpg://postgres:0808@127.0.0.1:5433/emergencias_prod"
    
    # Run the python cleaning script
    if [ -f ".venv/bin/python" ]; then
        .venv/bin/python clean_db.py
    else
        python3 clean_db.py
    fi
    
    # Kill the proxy process
    echo -e "${BLUE}[i] Cerrando conexión con el proxy de Cloud SQL...${NC}"
    kill $PROXY_PID
    wait $PROXY_PID 2>/dev/null
    echo -e "${GREEN}[✔] Conexión cerrada.${NC}"

else
    echo -e "${RED}[✘] Opción no válida. Cancelando operación.${NC}"
    exit 1
fi
