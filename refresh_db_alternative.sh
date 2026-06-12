#!/bin/bash

# Setup Colors for premium terminal output
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0;37m' # Normal Text

echo -e "${BLUE}==================================================================${NC}"
echo -e "${BLUE}    AUXILIO.AI — CONSOLA DE RESTAURACION DE BASE DE DATOS ALTERNATIVA  ${NC}"
echo -e "${BLUE}==================================================================${NC}"

# Find the absolute script directory
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$DIR"

DB_FILE="emergencias.db"

# 1. Cleaning Database
if [ -f "$DB_FILE" ]; then
    echo -e "${YELLOW}[!] Encontrada base de datos activa: $DB_FILE. Eliminando para limpieza total...${NC}"
    rm -f "$DB_FILE"
    if [ $? -eq 0 ]; then
        echo -e "${GREEN}[✔] Archivo $DB_FILE eliminado con éxito.${NC}"
    else
        echo -e "${RED}[✘] Error al intentar eliminar el archivo $DB_FILE. Verifica los permisos.${NC}"
        exit 1
    fi
else
    echo -e "${BLUE}[i] No se encontró un archivo de base de datos previo. Iniciando base de datos virgen...${NC}"
fi

# 2. Running Seeder Script
echo -e "${BLUE}[i] Ejecutando sembrador de base de datos multi-tenant alternativo (seed_alternative.py)...${NC}"

if [ -f ".venv/bin/python" ]; then
    .venv/bin/python seed_alternative.py
elif command -v python3 &> /dev/null; then
    echo -e "${YELLOW}[!] Entorno virtual (.venv) no detectado en ruta típica. Usando python3 del sistema...${NC}"
    python3 seed_alternative.py
else
    echo -e "${RED}[✘] No se pudo encontrar el intérprete de Python. Asegúrate de instalar dependencias y tener .venv configurado.${NC}"
    exit 1
fi

if [ $? -eq 0 ]; then
    echo -e "${BLUE}==================================================================${NC}"
    echo -e "${GREEN}  [✔] BASE DE DATOS RESTAURADA Y SEMBRADA CON CONFIGURACION ALTERNATIVA   ${NC}"
    echo -e "${BLUE}==================================================================${NC}"
    exit 0
else
    echo -e "${RED}[✘] Error crítico al ejecutar la siembra alternativa en la base de datos.${NC}"
    exit 1
fi
