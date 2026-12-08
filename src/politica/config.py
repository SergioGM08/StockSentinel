"""Supuestos y parametros de la politica de pedido.

Los supuestos de negocio compartidos con la exportacion (plazo, coste de
compra, tasa de mantenimiento) estan en ``src/supuestos.py`` y se importan
aqui; los parametros propios de la simulacion (periodos, rejillas, objetivo)
se definen en este fichero. Todo esta documentado en
``docs/politica_pedido.md``. Para cambiar algo basta con editarlo y volver a
ejecutar ``python -m src.politica.ejecutar``.
"""

from pathlib import Path

from src.supuestos import FECHA_CORTE_PRECIO, PCT_COSTE, PLAZO_SEMANAS, TASA_MANTENIMIENTO

# Raiz del repositorio: src/politica/config.py -> sube dos niveles.
RAIZ = Path(__file__).resolve().parents[2]
RUTA_VENTAS = RAIZ / "data" / "procesado" / "ventas_semanales.parquet"
RUTA_CALENDARIO = RAIZ / "data" / "procesado" / "calendario_semanal.parquet"
DIR_SALIDA = RAIZ / "output" / "politica"
DIR_FIGURAS = RAIZ / "docs" / "img"

# --- Operativa (supuestos) ---------------------------------------------------
PERIODO_REVISION = 1  # se revisa y se pide cada lunes
# Cada pedido debe cubrir hasta que llegue el siguiente: plazo + revision.
SEMANAS_PROTECCION = PLAZO_SEMANAS + PERIODO_REVISION

# --- Costes derivados de src/supuestos.py ------------------------------------
# Coste de mantener una unidad una semana, en proporcion al precio.
PCT_MANTENER_SEMANA = PCT_COSTE * TASA_MANTENIMIENTO / 52
# Una venta perdida cuesta el margen que se deja de ganar (no se recupera).
PCT_VENTA_PERDIDA = 1 - PCT_COSTE

# --- Periodos ------------------------------------------------------------------
# Validacion: se usa SOLO para elegir parametros (cuantil de minimo coste,
# colchon de la regla simple). Test: se evalua una vez, sin tocar nada.
# El primer lunes simulado es tambien el corte del precio de referencia.
INICIO_VALIDACION = FECHA_CORTE_PRECIO
INICIO_TEST = "2015-05-25"  # coincide con el backtest de prevision
FIN_TEST = "2016-05-16"  # ultima semana completa de M5
VENTANA_RESIDUOS = 104  # semanas de errores para los cuantiles

# --- Rejillas de parametros -----------------------------------------------------
# Rejillas finas alrededor del objetivo: cada familia se calibra en validacion
# al menor parametro que llega al servicio objetivo, y un paso grueso haria
# que unas familias se pasaran mas que otras (comparacion injusta).
CUANTILES = [0.50, 0.70, 0.80, 0.85, 0.90, 0.92, 0.94, 0.95, 0.96, 0.97, 0.98, 0.99, 0.995]
COLCHONES = [round(0.1 * i, 1) for i in range(0, 21)] + [2.5, 3.0]  # 0 % a 300 %
# Servicio de ciclo objetivo (semanas con demanda y sin rotura).
SERVICIO_OBJETIVO = 0.95
# Cuantil de referencia "P95" (se exporta como politica fija para comparar).
CUANTIL_OBJETIVO = 0.95
CUANTILES_EXPORTAR = [0.50, 0.80, 0.90, 0.95]

SEMILLA = 42
