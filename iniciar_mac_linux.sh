#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

echo "============================================================"
echo "  AZEROTHCOMPASS v1.0.0 - INICIANDO PUENTE LOCAL (WoW Forever)"
echo "============================================================"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] No se encontro Python 3.10+ instalado."
  echo "Instala Python 3 desde https://www.python.org/downloads/ (o con brew/apt) y vuelve a ejecutar este script."
  exit 1
fi

if [ ! -d ".venv" ]; then
  echo "[1/2] Creando entorno virtual (.venv)..."
  python3 -m venv .venv
  echo "[2/2] Instalando dependencias..."
  .venv/bin/pip install -r bridge/requirements.txt
fi

if [ ! -f "webapp/maps/1411.webp" ]; then
  echo "[MAPAS] Generando automaticamente los mapas de WoW: Forever desde tu instalacion local..."
  .venv/bin/python bridge/casc_extractor.py --only-missing || true
fi

exec .venv/bin/python bridge/bridge.py --open-qr "$@"
