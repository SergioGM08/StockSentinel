"""Carga de la muestra semanal de M5 en matrices serie x semana.

Trabajar con matrices (una fila por tienda-SKU, una columna por semana)
permite simular las 1.500 series a la vez con numpy, sin bucles por serie.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from src.politica import config
from src.supuestos import precio_referencia


@dataclass
class DatosSemanales:
    """Contenedor de la muestra en formato matricial.

    Attributes:
        demanda: Unidades vendidas [serie, semana]; NaN antes del lanzamiento.
        precio: Precio de venta semanal [serie, semana].
        semanas: Lunes de inicio de cada columna.
        series: Atributos de cada fila (tienda_id, sku_id, categoria...).
        calendario: Eventos y dias SNAP por semana, alineado con ``semanas``
            y extendido con las semanas futuras del calendario.
    """

    demanda: np.ndarray
    precio: np.ndarray
    semanas: pd.DatetimeIndex
    series: pd.DataFrame
    calendario: pd.DataFrame


def cargar_datos() -> DatosSemanales:
    """Lee los Parquet procesados (data/procesado) y los pivota a matrices.

    Returns:
        DatosSemanales con demanda, precio, calendario y atributos de serie.
    """
    ventas = pd.read_parquet(config.RUTA_VENTAS)
    claves = ["tienda_id", "sku_id"]
    tabla = ventas.pivot_table(
        index=claves, columns="semana_inicio", values=["unidades", "precio_venta"]
    )
    demanda = tabla["unidades"].to_numpy(dtype=float)
    precio = tabla["precio_venta"].to_numpy(dtype=float)
    semanas = pd.DatetimeIndex(tabla["unidades"].columns)

    # Antes de la primera venta el SKU no estaba a la venta: esas semanas no
    # son "demanda cero" y no deben entrar en errores ni en entrenamiento.
    vendio = np.cumsum(np.nan_to_num(demanda) > 0, axis=1) > 0
    demanda = np.where(vendio, demanda, np.nan)
    precio = pd.DataFrame(precio).ffill(axis=1).bfill(axis=1).to_numpy()

    atributos = (
        ventas[claves + ["estado", "departamento", "categoria"]]
        .drop_duplicates(claves)
        .set_index(claves)
    )
    series = atributos.loc[tabla.index].reset_index()
    # Precio de referencia SOLO con semanas anteriores al primer lunes
    # simulado: el coste unitario no puede depender de precios futuros.
    referencia = precio_referencia(ventas).reset_index()
    series = series.merge(referencia, on="sku_id", how="left")
    series["coste_unitario"] = series["precio_medio"] * config.PCT_COSTE

    calendario = pd.read_parquet(config.RUTA_CALENDARIO)
    calendario = calendario.set_index("semana_inicio").sort_index()
    return DatosSemanales(demanda, precio, semanas, series, calendario)
