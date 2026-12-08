"""Rutas del proyecto, relativas a la raíz del repositorio.

Centralizarlas evita rutas escritas a mano en cada script y permite ejecutar
todo desde VS Code sin depender del directorio de trabajo.
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DATA_RAW = RAIZ / "data" / "raw"
DATA_M5 = DATA_RAW / "m5"
DATA_PROCESADO = RAIZ / "data" / "procesado"
OUTPUT_PREVISION = RAIZ / "output" / "prevision"
OUTPUT_POWERBI = RAIZ / "output" / "powerbi"
