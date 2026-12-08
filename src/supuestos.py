"""Supuestos de negocio comunes a la politica de pedido y a la exportacion.

M5 no trae costes ni plazos de proveedor, asi que estos valores son SUPUESTOS
acordados con el usuario (ver ``docs/politica_pedido.md``). Viven en un unico
sitio para que la simulacion (``src/politica``) y las tablas de Power BI
(``src/exportar``) no puedan desincronizarse: antes estaban repetidos en los
dos ``config.py``.
"""

import numpy as np
import pandas as pd

# --- Operativa -------------------------------------------------------------------
PLAZO_SEMANAS = 1  # lo pedido el lunes llega el lunes siguiente

# --- Costes (en proporcion al precio de venta) ------------------------------------
PCT_COSTE = 0.60  # coste de compra = 60 % del precio
TASA_MANTENIMIENTO = 0.25  # mantener 1 $ de stock un ano cuesta 0,25 $

# --- Precio de referencia sin fuga de datos ---------------------------------------
# El coste unitario se calcula con el precio medio ANTERIOR al primer lunes
# simulado (inicio de la validacion de la politica). Si se usara el precio
# medio de todo el historico, el coste de 2014 dependeria de precios de 2016,
# que en ese momento no se conocian.
FECHA_CORTE_PRECIO = "2014-05-26"


def precio_referencia(semanal: pd.DataFrame, corte: str = FECHA_CORTE_PRECIO) -> pd.Series:
    """Precio medio de cada SKU usando solo semanas anteriores a ``corte``.

    Ejemplo: si un SKU costo 2,00 $ en 2013 y 2,50 $ en 2016, el precio de
    referencia es 2,00 $ (lo que se sabia el 26-05-2014), no 2,25 $.

    Si un SKU no tiene ningun precio antes del corte (se lanzo despues), se
    usa la media de sus 4 primeras semanas con precio: es lo primero que se
    habria sabido de el. En la muestra actual no ocurre con ningun SKU.

    Args:
        semanal: Ventas semanales con ``sku_id``, ``semana_inicio`` y ``precio_venta``.
        corte: Primer lunes que NO entra en la media (formato AAAA-MM-DD).

    Returns:
        Serie indexada por ``sku_id`` con el precio de referencia.
    """
    con_precio = semanal.dropna(subset=["precio_venta"])
    antes = con_precio[con_precio["semana_inicio"] < pd.Timestamp(corte)]
    precio = antes.groupby("sku_id")["precio_venta"].mean()
    faltan = np.setdiff1d(con_precio["sku_id"].unique(), precio.index)
    if len(faltan):
        primeras = (
            con_precio[con_precio["sku_id"].isin(faltan)]
            .sort_values("semana_inicio")
            .groupby(["sku_id", "semana_inicio"])["precio_venta"]
            .mean()
            .groupby(level="sku_id")
            .head(4)
            .groupby(level="sku_id")
            .mean()
        )
        precio = pd.concat([precio, primeras])
    return precio.rename("precio_medio").sort_index()


def coste_mantener_semana(valor_stock: np.ndarray | pd.Series | float) -> np.ndarray | float:
    """Coste de tener ``valor_stock`` $ (a coste) inmovilizados durante una semana.

    Args:
        valor_stock: Valor del stock a precio de coste.

    Returns:
        Coste de mantenimiento de una semana (25 % anual / 52).
    """
    return valor_stock * TASA_MANTENIMIENTO / 52
