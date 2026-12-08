"""Variables (features) para el modelo LightGBM.

Se entrena un modelo por horizonte (estrategia directa). Para el horizonte h,
toda variable de la semana objetivo t se calcula con datos hasta t-h, que es lo
último que se conoce en el origen. Así no hay fuga de datos y no hace falta
predecir de forma recursiva (que acumula errores).

Las variables de calendario (eventos, días SNAP) sí se usan en la propia
semana t porque se publican con antelación.
"""

import numpy as np
import pandas as pd

from src.prevision.config import CLAVES_SERIE

CATEGORICAS = ["tienda_id", "sku_id", "departamento", "categoria"]


def ampliar_con_futuro(semanal: pd.DataFrame, semanas_futuras: int) -> pd.DataFrame:
    """Añade filas vacías (unidades = NaN) tras la última semana de cada serie.

    Hacen falta para calcular las variables de las semanas que se prevén "a futuro".

    Args:
        semanal: Ventas semanales.
        semanas_futuras: Número de semanas a añadir por serie.

    Returns:
        Panel con las filas futuras añadidas.
    """
    ultima = semanal.groupby(
        CLAVES_SERIE + ["estado", "departamento", "categoria"], as_index=False, observed=True
    )["semana_inicio"].max()
    futuras = [
        ultima.assign(semana_inicio=ultima.semana_inicio + pd.Timedelta(weeks=k))
        for k in range(1, semanas_futuras + 1)
    ]
    panel = pd.concat([semanal, *futuras], ignore_index=True)
    return panel.sort_values(CLAVES_SERIE + ["semana_inicio"]).reset_index(drop=True)


def construir_variables(panel: pd.DataFrame, calendario: pd.DataFrame, h: int) -> pd.DataFrame:
    """Calcula las variables para el horizonte h.

    Args:
        panel: Ventas semanales (con filas futuras), ordenadas por serie y semana,
            sin huecos dentro de cada serie.
        calendario: Calendario semanal con eventos y días SNAP.
        h: Horizonte en semanas (1 a 4).

    Returns:
        Panel con las columnas de variables añadidas.
    """
    df = panel.copy()
    grupo = df.groupby(CLAVES_SERIE, observed=True)
    y = grupo["unidades"]

    # Últimas semanas conocidas en el origen (t-h, t-h-1, ...).
    for k in range(4):
        df[f"lag_{k + 1}_desde_origen"] = y.shift(h + k)
    # La misma semana del año anterior y sus vecinas (52 >= h, siempre conocida).
    df["lag_52"] = y.shift(52)
    df["media_52_vecinas"] = (y.shift(51) + y.shift(52) + y.shift(53)) / 3

    # Nivel y variabilidad reciente, cerrados en el origen.
    y_origen = y.shift(h)
    g = y_origen.groupby([df[c] for c in CLAVES_SERIE], observed=True)
    for ventana in (4, 8, 13, 26):
        df[f"media_{ventana}"] = g.transform(
            lambda s, v=ventana: s.rolling(v, min_periods=1).mean()
        )
    df["std_8"] = g.transform(lambda s: s.rolling(8, min_periods=2).std())
    df["pct_ceros_13"] = (
        (y_origen == 0)
        .astype(float)
        .groupby([df[c] for c in CLAVES_SERIE], observed=True)
        .transform(lambda s: s.rolling(13, min_periods=1).mean())
    )
    # Si la media de las últimas 4 semanas supera la de 26, la serie está en subida.
    df["tendencia_4_26"] = df["media_4"] / (df["media_26"] + 1)

    # Precio: el conocido en el origen y su relación con el precio habitual.
    # (No se usa el precio de la semana objetivo para no suponer que conocemos
    # promociones futuras.)
    precio_origen = grupo["precio_venta"].shift(h)
    df["precio_origen"] = precio_origen
    precio_habitual = precio_origen.groupby([df[c] for c in CLAVES_SERIE], observed=True).transform(
        lambda s: s.rolling(52, min_periods=4).median()
    )
    df["precio_relativo"] = precio_origen / precio_habitual

    # Calendario de la semana objetivo.
    df = df.merge(calendario, on="semana_inicio", how="left")
    df["semana_anio"] = df.semana_inicio.dt.isocalendar().week.astype(int)
    df["mes"] = df.semana_inicio.dt.month
    df["dias_snap"] = np.select(
        [df.estado == "CA", df.estado == "TX", df.estado == "WI"],
        [df.dias_snap_CA, df.dias_snap_TX, df.dias_snap_WI],
        default=0,
    )
    evento = df["evento"].fillna("")
    # Navidad: Walmart cierra el 25 y la semana cae; Acción de Gracias: pico previo.
    df["es_navidad"] = evento.str.contains("Christmas").astype(int)
    df["es_accion_gracias"] = evento.str.contains("Thanksgiving").astype(int)
    df["es_super_bowl"] = evento.str.contains("SuperBowl").astype(int)

    for c in CATEGORICAS:
        df[c] = df[c].astype("category")
    return df.drop(columns=["evento", "dias_snap_CA", "dias_snap_TX", "dias_snap_WI"])


def lista_variables(df: pd.DataFrame) -> list[str]:
    """Columnas que entran al modelo (todo menos claves, objetivo y auxiliares)."""
    excluir = {"semana_inicio", "unidades", "importe", "precio_venta", "estado"}
    return [c for c in df.columns if c not in excluir]
