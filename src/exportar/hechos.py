"""Construccion de las tablas de hechos con claves sustitutas."""

import pandas as pd

from src.exportar import config
from src.exportar.lectura import a_fecha_key


def _mapa(dim: pd.DataFrame, natural: str, clave: str) -> pd.Series:
    """Serie natural -> clave sustituta a partir de una dimension."""
    return dim.set_index(natural)[clave]


def _sustituir(
    df: pd.DataFrame, dim: pd.DataFrame, natural: str, clave: str, posicion: int
) -> pd.DataFrame:
    """Reemplaza la columna natural por la clave de la dimension.

    Args:
        df: Tabla de hechos.
        dim: Dimension con la clave natural y la sustituta.
        natural: Columna natural (p. ej. ``sku_id``).
        clave: Columna de clave sustituta (p. ej. ``producto_key``).
        posicion: Posicion donde insertar la clave.

    Returns:
        La tabla con la clave sustituta y sin la natural.
    """
    claves = df[natural].map(_mapa(dim, natural, clave)).astype("Int64")
    df = df.drop(columns=natural)
    df.insert(posicion, clave, claves)
    return df


def fact_ventas(
    ventas: pd.DataFrame, dim_producto: pd.DataFrame, dim_tienda: pd.DataFrame
) -> pd.DataFrame:
    """Ventas diarias por producto y tienda.

    Args:
        ventas: Ventas diarias procesadas.
        dim_producto: Dimension producto.
        dim_tienda: Dimension tienda.

    Returns:
        DataFrame fact_ventas.
    """
    df = pd.DataFrame(
        {
            "fecha_key": a_fecha_key(ventas["fecha"]),
            "sku_id": ventas["sku_id"],
            "tienda_id": ventas["tienda_id"],
            "unidades": ventas["unidades"].astype("Float64"),
            "importe": ventas["importe"].astype("Float64"),
            "precio_venta": ventas["precio_venta"].astype("Float64"),
        }
    )
    df = _sustituir(df, dim_producto, "sku_id", "producto_key", 1)
    return _sustituir(df, dim_tienda, "tienda_id", "tienda_key", 2)


def fact_prevision(
    prev: pd.DataFrame,
    dim_producto: pd.DataFrame,
    dim_tienda: pd.DataFrame,
    dim_modelo: pd.DataFrame,
) -> pd.DataFrame:
    """Previsiones por semana objetivo, modelo y origen.

    Args:
        prev: Salida de ``src/prevision`` con claves naturales.
        dim_producto: Dimension producto.
        dim_tienda: Dimension tienda.
        dim_modelo: Dimension modelo.

    Returns:
        DataFrame fact_prevision.
    """
    df = prev.copy()
    df.insert(0, "semana_key", a_fecha_key(df.pop("semana_inicio")))
    df["fecha_origen"] = pd.to_datetime(df["fecha_origen"]).dt.date
    df = _sustituir(df, dim_producto, "sku_id", "producto_key", 1)
    df = _sustituir(df, dim_tienda, "tienda_id", "tienda_key", 2)
    df = _sustituir(df, dim_modelo, "modelo", "modelo_key", 3)
    for col in ("horizonte_semanas", "fold"):
        df[col] = df[col].astype("Int64")
    for col in ("prev_p50", "prev_p80", "prev_p90", "prev_p95", "unidades_reales"):
        df[col] = df[col].astype("Float64")
    return df


def fact_simulacion_stock(
    sim: pd.DataFrame, dim_producto: pd.DataFrame, dim_tienda: pd.DataFrame
) -> pd.DataFrame:
    """Simulacion semanal de stock por politica (salida de ``src/politica``)."""
    df = _sustituir(sim.copy(), dim_producto, "sku_id", "producto_key", 1)
    return _sustituir(df, dim_tienda, "tienda_id", "tienda_key", 2)


def fact_pedido(
    ped: pd.DataFrame,
    dim_producto: pd.DataFrame,
    dim_tienda: pd.DataFrame,
    dim_modelo: pd.DataFrame,
) -> pd.DataFrame:
    """Pedidos recomendados por lunes y politica (salida de ``src/politica``)."""
    df = ped.copy()
    df["modelo"] = df["modelo"].replace(config.ALIAS_MODELO)
    df = _sustituir(df, dim_producto, "sku_id", "producto_key", 1)
    df = _sustituir(df, dim_tienda, "tienda_id", "tienda_key", 2)
    return _sustituir(df, dim_modelo, "modelo", "modelo_key", 4)
