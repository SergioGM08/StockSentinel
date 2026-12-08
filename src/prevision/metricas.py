"""Métricas de error.

Convención de signo: error = previsión - real. Sesgo > 0 significa que el
modelo prevé de más (exceso de stock); < 0, de menos (riesgo de rotura).
"""

import numpy as np
import pandas as pd


def resumen_errores(
    df: pd.DataFrame, por: list[str], col_prev: str = "prev_p50", col_real: str = "unidades_reales"
) -> pd.DataFrame:
    """Calcula MAE, WAPE y sesgo por grupo.

    * MAE: error absoluto medio, en unidades por semana.
    * WAPE: suma de errores absolutos / suma de ventas. A diferencia del MAPE
      no explota con semanas de 0 ventas y pondera por volumen.
    * Sesgo: suma de errores / suma de ventas.

    Args:
        df: Previsiones con valor real.
        por: Columnas de agrupación.
        col_prev: Columna de previsión a evaluar.
        col_real: Columna con la venta real.

    Returns:
        Una fila por grupo con n, unidades_reales, mae, wape y sesgo.
    """
    d = df.assign(_err=df[col_prev] - df[col_real])
    d["_abs"] = d["_err"].abs()
    g = d.groupby(por, observed=True)
    out = g.agg(
        n=("_err", "size"),
        unidades_reales=(col_real, "sum"),
        mae=("_abs", "mean"),
        _sum_abs=("_abs", "sum"),
        _sum_err=("_err", "sum"),
    ).reset_index()
    out["wape"] = out._sum_abs / out.unidades_reales.replace(0, np.nan)
    out["sesgo"] = out._sum_err / out.unidades_reales.replace(0, np.nan)
    return out.drop(columns=["_sum_abs", "_sum_err"])


def calibracion_cuantiles(
    df: pd.DataFrame,
    cuantiles: dict[float, str],
    por: list[str] | None = None,
    col_real: str = "unidades_reales",
) -> pd.DataFrame:
    """Cobertura y pérdida pinball de cada cuantil.

    Cobertura = % de semanas en que la venta real quedó por debajo (o igual) del
    cuantil. Un P90 bien calibrado cubre ~90 %. La pinball es la pérdida que
    optimiza la regresión cuantílica: penaliza más quedarse corto en cuantiles altos.

    Args:
        df: Previsiones con valor real.
        cuantiles: Diccionario {cuantil: columna}.
        por: Columnas de agrupación opcionales.
        col_real: Columna con la venta real.

    Returns:
        Una fila por grupo y cuantil con cobertura y pinball.
    """
    por = por or []
    filas = []
    for q, col in cuantiles.items():
        d = df.dropna(subset=[col])
        diff = d[col_real] - d[col]
        d = d.assign(
            _cubre=(d[col_real] <= d[col]).astype(float),
            _pinball=np.maximum(q * diff, (q - 1) * diff),
        )
        g = d.groupby(por, observed=True) if por else d.assign(_t=0).groupby("_t")
        r = g.agg(cobertura=("_cubre", "mean"), pinball=("_pinball", "mean")).reset_index()
        filas.append(r.drop(columns="_t", errors="ignore").assign(cuantil=q))
    return pd.concat(filas, ignore_index=True)


def wape_por_nivel(
    df: pd.DataFrame,
    niveles: dict[str, list[str]],
    col_prev: str = "prev_p50",
    col_real: str = "unidades_reales",
) -> pd.DataFrame:
    """WAPE tras sumar previsiones y ventas a distintos niveles de agregación.

    Sirve para dar contexto: el error por SKU y semana es mucho mayor que el de
    la tienda entera, porque al sumar series los errores se compensan.

    Args:
        df: Previsiones con valor real y columna "modelo".
        niveles: Diccionario nombre_nivel -> columnas que definen el nivel
            (además de modelo y semana_inicio).
        col_prev: Columna de previsión.
        col_real: Columna con la venta real.

    Returns:
        Una fila por nivel y modelo con el WAPE.
    """
    filas = []
    for nombre, claves in niveles.items():
        agregado = df.groupby(["modelo", "semana_inicio", *claves], observed=True)[
            [col_prev, col_real]
        ].sum()
        agregado["_abs"] = (agregado[col_prev] - agregado[col_real]).abs()
        r = agregado.groupby("modelo")[["_abs", col_real]].sum()
        filas.append(
            pd.DataFrame(
                {"nivel": nombre, "modelo": r.index, "wape": (r._abs / r[col_real]).values}
            )
        )
    return pd.concat(filas, ignore_index=True)
