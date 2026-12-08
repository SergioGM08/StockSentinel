"""Comparacion justa entre politicas: a IGUAL nivel de servicio.

Comparar el stock de dos politicas solo tiene sentido si dan el mismo
servicio: con mas stock siempre se rompe menos. Antes se comparaba la regla
simple calibrada al 95 % con un P95 fijo de LightGBM, que no estaban
calibrados al mismo objetivo. Aqui se hace de dos formas complementarias:

1. **Calibrada en validacion (ex ante, la operativa real).** Para cada
   familia se elige en el ano de validacion el parametro mas pequeno (colchon
   o cuantil) que llega al servicio objetivo, y se aplica sin tocar en el
   test. Es lo que haria un comercio: ajustar con el pasado y aplicar.
   Pega: en test cada familia acaba un poco por encima o por debajo del 95 %.

2. **Interpolada en test (ex post, igual servicio exacto).** Con la curva
   servicio-stock de cada familia en test se interpola el stock que da
   exactamente un 95 %. No es operable (usa el test), pero quita el ruido
   de que unas familias se pasen mas que otras del objetivo.

Si las dos formas dicen lo mismo, la conclusion es robusta.
"""

import numpy as np
import pandas as pd

KPI_INTERPOLADOS = ["stock_medio_eur", "coste_total", "fill_rate"]


def calibrar(res_val: pd.DataFrame, objetivo: float) -> dict[str, dict]:
    """Elige en validacion el menor parametro de cada familia que llega al objetivo.

    Args:
        res_val: Barrido de validacion (salida de ``barrido``).
        objetivo: Servicio de ciclo objetivo (0-1).

    Returns:
        Diccionario familia -> {"parametro", "servicio_validacion", "alcanza"}.
        Si ninguna opcion de la rejilla llega, se usa la mayor y
        ``alcanza`` es False.
    """
    v = res_val[res_val["categoria"] == "TODAS"]
    eleccion = {}
    for familia, g in v.groupby("familia"):
        g = g.sort_values("parametro")
        llegan = g[g["servicio_ciclo"] >= objetivo]
        fila = llegan.iloc[0] if len(llegan) else g.iloc[-1]
        eleccion[familia] = {
            "parametro": float(fila["parametro"]),
            "servicio_validacion": float(fila["servicio_ciclo"]),
            "alcanza": bool(len(llegan)),
        }
    return eleccion


def interpolar_a_servicio(curva: pd.DataFrame, objetivo: float) -> dict[str, float]:
    """Interpola linealmente los KPI de una familia en el servicio objetivo.

    Ejemplo: si con colchon 90 % el servicio es 94,6 % y el stock 150 k$, y
    con 100 % es 95,4 % y 160 k$, al 95 % le corresponden 155 k$.

    Args:
        curva: Filas de una familia en un periodo (un punto por parametro).
        objetivo: Servicio de ciclo objetivo (0-1).

    Returns:
        KPI interpolados; NaN si el objetivo queda fuera de la curva.
    """
    c = curva.sort_values("parametro")
    # La curva debe ser creciente para interpolar; el servicio sube con el
    # parametro salvo ruido minimo, que se elimina con el maximo acumulado.
    x = np.maximum.accumulate(c["servicio_ciclo"].to_numpy())
    if not x[0] <= objetivo <= x[-1]:
        return {k: float("nan") for k in KPI_INTERPOLADOS}
    return {k: float(np.interp(objetivo, x, c[k].to_numpy())) for k in KPI_INTERPOLADOS}


def comparar(res_tst: pd.DataFrame, calibrado: dict[str, dict], objetivo: float) -> pd.DataFrame:
    """Tabla de comparacion a igual servicio, por familia.

    Args:
        res_tst: Barrido del test.
        calibrado: Salida de ``calibrar`` (parametros elegidos en validacion).
        objetivo: Servicio de ciclo objetivo (0-1).

    Returns:
        Una fila por familia con KPI de test de la version calibrada en
        validacion y KPI interpolados al servicio objetivo, y el ahorro de
        stock frente a la regla simple en ambas formas.
    """
    t = res_tst[res_tst["categoria"] == "TODAS"]
    filas = []
    for familia, elegido in calibrado.items():
        curva = t[t["familia"] == familia]
        punto = curva[np.isclose(curva["parametro"], elegido["parametro"])].iloc[0]
        interp = interpolar_a_servicio(curva, objetivo)
        filas.append(
            {
                "familia": familia,
                "parametro_validacion": elegido["parametro"],
                "servicio_validacion": elegido["servicio_validacion"],
                "servicio_test": punto["servicio_ciclo"],
                "fill_rate_test": punto["fill_rate"],
                "stock_medio_test": punto["stock_medio_eur"],
                "coste_total_test": punto["coste_total"],
                "stock_medio_interpolado": interp["stock_medio_eur"],
                "coste_total_interpolado": interp["coste_total"],
                "fill_rate_interpolado": interp["fill_rate"],
            }
        )
    tabla = pd.DataFrame(filas).set_index("familia")
    ref = tabla.loc["regla_simple"]
    for forma in ("test", "interpolado"):
        tabla[f"dif_stock_vs_regla_{forma}"] = (
            tabla[f"stock_medio_{forma}"] / ref[f"stock_medio_{forma}"] - 1
        )
        tabla[f"dif_coste_vs_regla_{forma}"] = (
            tabla[f"coste_total_{forma}"] / ref[f"coste_total_{forma}"] - 1
        )
    return tabla.reset_index()
