"""Construccion de las dimensiones del modelo en estrella."""

import numpy as np
import pandas as pd

from src import supuestos
from src.exportar import config

NOMBRES_DIA = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
NOMBRES_MES = [
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
]


def dim_tienda(ventas: pd.DataFrame) -> pd.DataFrame:
    """Una fila por tienda, con clave ordenada por ``tienda_id``.

    Args:
        ventas: Ventas diarias con tienda_id y estado.

    Returns:
        DataFrame dim_tienda.
    """
    dim = (
        ventas[["tienda_id", "estado"]]
        .drop_duplicates()
        .sort_values("tienda_id")
        .reset_index(drop=True)
    )
    dim.insert(0, "tienda_key", pd.array(np.arange(1, len(dim) + 1), dtype="Int64"))
    return dim


def _clase_abc(importe: pd.Series) -> pd.Series:
    """Clasifica por importe acumulado descendente (A/B/C)."""
    orden = importe.sort_values(ascending=False)
    acumulado = orden.cumsum() / orden.sum()
    # Se usa el acumulado ANTES del producto para que el que cruza el umbral
    # siga en la clase superior.
    previo = acumulado.shift(fill_value=0.0)
    clase = np.where(previo < config.UMBRAL_A, "A", np.where(previo < config.UMBRAL_B, "B", "C"))
    return pd.Series(clase, index=orden.index).reindex(importe.index)


def _patron_demanda(semanal: pd.DataFrame) -> pd.Series:
    """Patron Syntetos-Boylan por SKU sobre la demanda semanal total."""
    total = semanal.groupby(["sku_id", "semana_inicio"])["unidades"].sum()

    def clasificar(serie: pd.Series) -> str:
        positivas = serie[serie > 0]
        if len(positivas) < 2:
            return "intermitente"
        adi = len(serie) / len(positivas)
        cv2 = (positivas.std(ddof=0) / positivas.mean()) ** 2
        if adi < config.CORTE_ADI:
            return "suave" if cv2 < config.CORTE_CV2 else "erratica"
        return "intermitente" if cv2 < config.CORTE_CV2 else "irregular"

    return total.groupby(level="sku_id").apply(clasificar)


def dim_producto(sku: pd.DataFrame, ventas: pd.DataFrame, semanal: pd.DataFrame) -> pd.DataFrame:
    """Una fila por SKU con atributos, costes simulados y clasificaciones.

    Args:
        sku: Muestra de SKU con departamento, categoria y precio_medio.
        ventas: Ventas diarias (para el importe de la clase ABC).
        semanal: Ventas semanales (para el precio de referencia y el patron de demanda).

    Returns:
        DataFrame dim_producto.
    """
    dim = sku.sort_values("sku_id").reset_index(drop=True)
    # precio_medio es el precio de REFERENCIA (media hasta el 25-05-2014), el
    # mismo que usa la simulacion: con la media de todo el historico, el coste
    # de 2014 dependeria de precios de 2016 (fuga de datos).
    referencia = supuestos.precio_referencia(semanal)
    dim["precio_medio"] = dim["sku_id"].map(referencia)
    dim.insert(0, "producto_key", pd.array(np.arange(1, len(dim) + 1), dtype="Int64"))
    dim["coste_unitario"] = dim["precio_medio"] * supuestos.PCT_COSTE
    dim["lead_time_semanas"] = pd.array([config.LEAD_TIME_SEMANAS] * len(dim), dtype="Int64")
    importe = ventas.groupby("sku_id")["importe"].sum()
    dim["clase_abc"] = dim["sku_id"].map(_clase_abc(importe)).fillna("C")
    dim["patron_demanda"] = dim["sku_id"].map(_patron_demanda(semanal))
    return dim


def dim_modelo(campeon: str) -> pd.DataFrame:
    """Modelos de prevision, con el campeon marcado.

    Args:
        campeon: Nombre del modelo con menor WAPE en backtest.

    Returns:
        DataFrame dim_modelo.
    """
    dim = pd.DataFrame(config.MODELOS, columns=["modelo", "descripcion"])
    dim.insert(0, "modelo_key", pd.array(np.arange(1, len(dim) + 1), dtype="Int64"))
    dim["es_campeon"] = dim["modelo"] == campeon
    return dim


def dim_fecha(calendario: pd.DataFrame, inicio: pd.Timestamp, fin: pd.Timestamp) -> pd.DataFrame:
    """Calendario diario continuo entre ``inicio`` y ``fin``.

    Los dias fuera del calendario de M5 (semanas futuras) quedan sin eventos.

    Args:
        calendario: Calendario diario de M5 con eventos y SNAP por estado.
        inicio: Primer dia.
        fin: Ultimo dia.

    Returns:
        DataFrame dim_fecha, marcable como tabla de fechas en Power BI.
    """
    fechas = pd.date_range(inicio, fin, freq="D")
    dim = pd.DataFrame({"fecha": fechas})
    cal = calendario.assign(fecha=pd.to_datetime(calendario["fecha"]))
    dim = dim.merge(cal, on="fecha", how="left")
    iso = dim["fecha"].dt.isocalendar()
    eventos = dim[["event_name_1", "event_name_2"]].apply(
        lambda f: " / ".join(v for v in f if isinstance(v, str) and v), axis=1
    )
    tipos = dim[["event_type_1", "event_type_2"]].apply(
        lambda f: " / ".join(v for v in f if isinstance(v, str) and v), axis=1
    )
    salida = pd.DataFrame(
        {
            "fecha_key": dim["fecha"].dt.strftime("%Y%m%d").astype("Int64"),
            "fecha": dim["fecha"].dt.date,
            "dia_semana": dim["fecha"].dt.dayofweek.map(lambda d: NOMBRES_DIA[d]),
            "num_dia_semana": (dim["fecha"].dt.dayofweek + 1).astype("Int64"),
            "semana_inicio": (
                dim["fecha"] - pd.to_timedelta(dim["fecha"].dt.dayofweek, unit="D")
            ).dt.date,
            "semana_iso": iso["week"].astype("Int64"),
            "anio_iso": iso["year"].astype("Int64"),
            "mes": dim["fecha"].dt.month.astype("Int64"),
            "nombre_mes": dim["fecha"].dt.month.map(lambda m: NOMBRES_MES[m - 1]),
            "trimestre": dim["fecha"].dt.quarter.astype("Int64"),
            "anio": dim["fecha"].dt.year.astype("Int64"),
            "evento": eventos.replace("", pd.NA),
            "tipo_evento": tipos.replace("", pd.NA),
            # En M5 los festivos oficiales son los eventos de tipo National.
            "es_festivo": tipos.str.contains("National", na=False),
        }
    )
    # SNAP depende del estado, asi que se deja una columna por estado.
    for estado in ("CA", "TX", "WI"):
        salida[f"snap_{estado}"] = dim[f"snap_{estado}"].fillna(0).astype(bool)
    return salida
