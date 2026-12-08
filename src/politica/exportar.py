"""Escritura de las tablas de la politica para Power BI (Parquet).

Las claves de producto y tienda las asigna el pipeline de exportacion comun
(src/exportar) a partir de ``sku_id`` y ``tienda_id``; aqui se dejan las
claves naturales para no depender del orden de ejecucion de otros modulos.
Las fechas ya van como ``fecha_key`` entero yyyymmdd, igual que dim_fecha.
"""

import json
from datetime import datetime

import numpy as np
import pandas as pd

from src.politica import config
from src.politica.datos import DatosSemanales
from src.politica.metricas import kpis

H = config.SEMANAS_PROTECCION


def tabla_politicas(eleccion: dict) -> pd.DataFrame:
    """Construye dim_politica con las 6 politicas exportadas.

    Args:
        eleccion: Parametros elegidos en validacion.

    Returns:
        DataFrame dim_politica.
    """
    colchon = eleccion["colchon_regla_simple_95"]
    cuantil_95 = eleccion["cuantil_lightgbm_95"]
    # Las politicas 1-3 son cuantiles fijos y se etiquetan como tales (antes
    # "Servicio 80 %" daba a entender un servicio que no tienen). La 4 y la 6
    # son las dos calibradas en validacion al MISMO servicio objetivo (95 %),
    # para que su comparacion sea justa.
    filas = [
        (1, "cuantil_fijo", 0.50, "P50", False),
        (2, "cuantil_fijo", 0.80, "P80", False),
        (3, "cuantil_fijo", 0.90, "P90", False),
        (4, "servicio_calibrado", cuantil_95, "Servicio 95 %", True),
        (5, "minimo_coste", None, "Mínimo coste", False),
        (6, "regla_simple", None, f"Regla simple (+{colchon:.0%})", False),
    ]
    dim = pd.DataFrame(
        filas, columns=["politica_key", "tipo", "cuantil_objetivo", "etiqueta", "es_objetivo"]
    )
    dim["orden"] = dim["politica_key"]
    dim["politica_key"] = dim["politica_key"].astype("Int64")
    dim["cuantil_objetivo"] = dim["cuantil_objetivo"].astype("Float64")
    return dim


def a_fecha_key(fechas: pd.DatetimeIndex) -> np.ndarray:
    """Convierte fechas a entero yyyymmdd."""
    return fechas.strftime("%Y%m%d").astype(int)


def exportar(
    datos: DatosSemanales,
    tabla: dict,
    sims: dict,
    semanas: range,
    t_futuro: int,
    eleccion: dict,
    alfa_serie: np.ndarray,
) -> None:
    """Escribe dim_politica, fact_simulacion_stock, fact_pedido y resumenes.

    Args:
        datos: Muestra semanal.
        tabla: Niveles S precalculados del periodo de test.
        sims: Simulaciones del test por (familia, parametro).
        semanas: Lunes del test.
        t_futuro: Indice del proximo lunes (sin datos de demanda).
        eleccion: Parametros elegidos en validacion.
        alfa_serie: Cuantil de minimo coste aplicado a cada serie.
    """
    dim = tabla_politicas(eleccion)
    colchon = eleccion["colchon_regla_simple_95"]
    # politica_key -> (familia, parametro, modelo, cuantil por serie)
    n_series = len(datos.series)
    mapa = {
        1: ("regresion_cuantilica", 0.50, "lightgbm", np.full(n_series, 0.50)),
        2: ("regresion_cuantilica", 0.80, "lightgbm", np.full(n_series, 0.80)),
        3: ("regresion_cuantilica", 0.90, "lightgbm", np.full(n_series, 0.90)),
        4: (
            "regresion_cuantilica",
            eleccion["cuantil_lightgbm_95"],
            "lightgbm",
            np.full(n_series, eleccion["cuantil_lightgbm_95"]),
        ),
        5: ("regresion_cuantilica", "min_coste", "lightgbm", alfa_serie),
        6: ("regla_simple", colchon, "media_4_semanas", np.full(n_series, np.nan)),
    }
    claves = datos.series[["sku_id", "tienda_id"]]
    lunes = datos.semanas[list(semanas)]
    lunes_futuro = datos.semanas[0] + pd.Timedelta(weeks=t_futuro)
    coste = datos.series["coste_unitario"].to_numpy()

    simulacion, pedidos, resumen = [], [], []
    for key, (familia, param, modelo, alfas) in mapa.items():
        sim = sims[(familia, param)]
        k = len(semanas)
        base = pd.DataFrame(
            {
                "semana_key": np.tile(a_fecha_key(lunes), n_series),
                "sku_id": np.repeat(claves["sku_id"], k),
                "tienda_id": np.repeat(claves["tienda_id"], k),
                "politica_key": key,
            }
        )
        cols = [
            "stock_inicial",
            "recepcion",
            "demanda",
            "unidades_servidas",
            "unidades_perdidas",
            "stock_final",
            "pedido_emitido",
            "stock_medio",
        ]
        bloque = base.assign(**{c: sim[c].ravel() for c in cols})
        # Para el servicio de ciclo solo cuentan semanas con el SKU lanzado.
        bloque["lanzado"] = sim["lanzado"].ravel()
        simulacion.append(bloque)

        # Prevision central del horizonte: P50 del mismo modelo (o la media
        # movil en la regla simple), para separar demanda y stock de seguridad.
        def p50(t: int, familia: str = familia) -> np.ndarray:
            if familia == "regla_simple":
                return tabla["regla_simple"][(0.0, t)]
            return tabla["regresion_cuantilica"][(0.50, t)]

        # Fila del proximo lunes: el stock final mas lo que llega ese dia.
        stock_fut = sim["stock_final"][:, -1] + sim["pedido_emitido"][:, -1]
        s_fut = np.maximum(0, tabla[familia][(param, t_futuro)])
        pedido_fut = np.maximum(0, np.ceil(s_fut - stock_fut - 1e-9))
        bloques = [
            (
                lunes,
                sim["stock_disponible"],
                sim["en_transito"],
                np.stack([p50(t) for t in semanas], axis=1),
                sim["nivel_objetivo"],
                sim["pedido_emitido"],
                "backtest",
            ),
            (
                pd.DatetimeIndex([lunes_futuro]),
                stock_fut[:, None],
                np.zeros((n_series, 1)),
                p50(t_futuro)[:, None],
                s_fut[:, None],
                pedido_fut[:, None],
                "futuro",
            ),
        ]
        for fechas, disp, trans, centro, s, q, tipo in bloques:
            kk = len(fechas)
            pedidos.append(
                pd.DataFrame(
                    {
                        "fecha_pedido_key": np.tile(a_fecha_key(fechas), n_series),
                        "sku_id": np.repeat(claves["sku_id"], kk),
                        "tienda_id": np.repeat(claves["tienda_id"], kk),
                        "politica_key": key,
                        "modelo": modelo,
                        "tipo": tipo,
                        "stock_disponible": disp.ravel(),
                        "en_transito": trans.ravel(),
                        "demanda_prev_horizonte": centro.ravel(),
                        "demanda_diaria_p50": centro.ravel() / (7 * H),
                        "cuantil_aplicado": np.repeat(alfas, kk),
                        "stock_seguridad": (s - centro).ravel(),
                        "nivel_objetivo": s.ravel(),
                        "cantidad_recomendada": q.ravel(),
                        "importe_pedido": (q * coste[:, None]).ravel(),
                    }
                )
            )
        fila = dim.loc[dim.politica_key == key].iloc[0]
        resumen.append(
            {"politica_key": key, "etiqueta": fila["etiqueta"], **kpis(sim, datos.series)}
        )

    fact_sim = pd.concat(simulacion, ignore_index=True)
    fact_ped = pd.concat(pedidos, ignore_index=True)
    for df in (fact_sim, fact_ped):
        for c in ("politica_key", "semana_key", "fecha_pedido_key"):
            if c in df:
                df[c] = df[c].astype("Int64")
        for c in df.columns:
            if df[c].dtype == float:
                df[c] = df[c].astype("Float64")
    salida = config.DIR_SALIDA
    dim.to_parquet(salida / "dim_politica.parquet", index=False)
    fact_sim.to_parquet(salida / "fact_simulacion_stock.parquet", index=False)
    fact_ped.to_parquet(salida / "fact_pedido.parquet", index=False)
    pd.DataFrame(resumen).to_csv(salida / "resumen_politicas_test.csv", index=False)
    meta = {
        "fecha_ejecucion": datetime.now().isoformat(timespec="seconds"),
        "periodo_test": [str(lunes[0].date()), str(lunes[-1].date())],
        "proximo_pedido": str(lunes_futuro.date()),
        "eleccion_validacion": eleccion,
        "supuestos": {
            "plazo_semanas": config.PLAZO_SEMANAS,
            "pct_coste": config.PCT_COSTE,
            "tasa_mantenimiento_anual": config.TASA_MANTENIMIENTO,
        },
    }
    (salida / "_metadata_politica.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
