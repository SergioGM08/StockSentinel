"""Rutas y supuestos del paso de exportacion a Power BI.

Este modulo junta las salidas de ``src/prevision`` y ``src/politica`` con los
datos procesados y las escribe como modelo en estrella en ``output/powerbi/``.
Los supuestos de coste y plazo NO se definen aqui: estan en
``src/supuestos.py``, el mismo sitio que usa la politica, para que no puedan
desincronizarse.
"""

from pathlib import Path

from src.supuestos import PLAZO_SEMANAS

# Raiz del repositorio: src/exportar/config.py -> sube dos niveles.
RAIZ = Path(__file__).resolve().parents[2]
DIR_PROCESADO = RAIZ / "data" / "procesado"
DIR_PREVISION = RAIZ / "output" / "prevision"
DIR_POLITICA = RAIZ / "output" / "politica"
DIR_SALIDA = RAIZ / "output" / "powerbi"

# --- Supuestos (definidos en src/supuestos.py) ---------------------------------
LEAD_TIME_SEMANAS = PLAZO_SEMANAS

# --- Clasificaciones de producto ---------------------------------------------
# ABC por importe acumulado: A hasta el 80 %, B hasta el 95 %, C el resto.
UMBRAL_A = 0.80
UMBRAL_B = 0.95
# Syntetos-Boylan sobre demanda semanal: intervalo medio entre semanas con
# venta (ADI) y variabilidad al cuadrado del tamano (CV2).
CORTE_ADI = 1.32
CORTE_CV2 = 0.49

# Modelos que pueden aparecer en previsiones o pedidos. El orden fija la clave.
MODELOS = [
    ("naive_estacional", "Naive estacional: repite la semana de hace 52 semanas"),
    ("holt_winters", "Holt-Winters con estacionalidad anual"),
    ("lightgbm", "LightGBM con regresion cuantilica"),
    ("media_movil_4", "Media de las ultimas 4 semanas"),
]
# La politica llama distinto al mismo previsor de la regla simple; se unifica
# para que pedido y prevision compartan una sola fila de dim_modelo.
ALIAS_MODELO = {"media_4_semanas": "media_movil_4"}
MODELO_CAMPEON_POR_DEFECTO = "lightgbm"
