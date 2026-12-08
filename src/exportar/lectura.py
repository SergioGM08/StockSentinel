"""Lectura tolerante de tablas en Parquet o CSV."""

from pathlib import Path

import pandas as pd


def leer_tabla(directorio: Path, nombre: str, obligatoria: bool = True) -> pd.DataFrame | None:
    """Lee ``nombre`` desde ``directorio`` en Parquet o, si no existe, en CSV.

    El pipeline guarda Parquet, pero la copia compartida de los datos esta en
    CSV; aceptar ambos evita mantener dos versiones del codigo.

    Args:
        directorio: Carpeta donde buscar.
        nombre: Nombre del fichero sin extension.
        obligatoria: Si es True, falla cuando no se encuentra.

    Returns:
        El DataFrame, o None si no existe y no es obligatoria.

    Raises:
        FileNotFoundError: Si la tabla es obligatoria y no existe.
    """
    for extension, lector in ((".parquet", pd.read_parquet), (".csv", pd.read_csv)):
        ruta = directorio / f"{nombre}{extension}"
        if ruta.exists():
            return lector(ruta)
    if obligatoria:
        raise FileNotFoundError(f"No se encuentra {nombre} en {directorio}")
    return None


def a_fecha_key(fechas: pd.Series) -> pd.Series:
    """Convierte fechas a entero yyyymmdd, el formato de las claves de fecha."""
    return pd.to_datetime(fechas).dt.strftime("%Y%m%d").astype("Int64")
