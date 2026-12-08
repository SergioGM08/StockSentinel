"""Backtest con origen rodante y previsión a futuro.

En cada origen (un domingo) se simula que solo se conoce el pasado: cada modelo
se entrena con las semanas hasta ese día y prevé las 4 siguientes. Después se
avanza 4 semanas y se repite. El último origen es el final de los datos y genera
la previsión "a futuro" (sin valor real).
"""

import logging
import time
from collections.abc import Callable
from functools import partial

import pandas as pd

from src.prevision import modelos
from src.prevision.config import CLAVES_SERIE, ConfigBacktest, columna_cuantil
from src.prevision.variables import ampliar_con_futuro, construir_variables

log = logging.getLogger(__name__)


def comprobar_series_continuas(semanal: pd.DataFrame) -> None:
    """Verifica que no hay semanas sin fila dentro de la vida de cada serie.

    Los lags se calculan desplazando filas, así que un hueco haría que "lag_52"
    no fuera de verdad la semana de hace un año.

    Args:
        semanal: Ventas semanales.

    Raises:
        ValueError: Si alguna serie tiene huecos o filas duplicadas.
    """
    g = semanal.groupby(CLAVES_SERIE, observed=True)["semana_inicio"]
    esperadas = (g.max() - g.min()).dt.days // 7 + 1
    if (
        not (g.size() == esperadas).all()
        or semanal.duplicated(CLAVES_SERIE + ["semana_inicio"]).any()
    ):
        raise ValueError("Hay series con semanas que faltan o duplicadas.")


def ejecutar(
    semanal: pd.DataFrame,
    calendario: pd.DataFrame,
    cfg: ConfigBacktest,
    incluir_futuro: bool = True,
) -> pd.DataFrame:
    """Ejecuta el backtest de los cuatro modelos.

    Args:
        semanal: Ventas semanales (data/procesado/ventas_semanales.parquet).
        calendario: Calendario semanal (data/procesado/calendario_semanal.parquet).
        cfg: Configuración del backtest.
        incluir_futuro: Si es True, añade la previsión desde el último domingo con datos.

    Returns:
        Previsiones en formato largo con valor real (null en las filas futuras).
    """
    comprobar_series_continuas(semanal)
    fin_datos = semanal.semana_inicio.max() + pd.Timedelta(days=6)
    origenes = [(i + 1, "backtest", o) for i, o in enumerate(cfg.origenes())]
    if incluir_futuro:
        origenes.append((0, "futuro", fin_datos))

    # Las variables de LightGBM se calculan una vez por horizonte sobre todo el
    # panel: cada fila solo usa datos hasta t-h, así que sirven para cualquier origen.
    panel = ampliar_con_futuro(semanal, cfg.horizonte)
    variables = {h: construir_variables(panel, calendario, h) for h in range(1, cfg.horizonte + 1)}

    resultados = []
    for fold, tipo, origen in origenes:
        if tipo == "backtest" and origen + pd.Timedelta(weeks=cfg.horizonte) > fin_datos:
            log.warning(
                "Origen %s sin %d semanas reales posteriores; se omite.",
                origen.date(),
                cfg.horizonte,
            )
            continue
        historia = semanal[semanal.semana_inicio <= origen - pd.Timedelta(days=6)]
        pasos: list[tuple[str, Callable[[], pd.DataFrame]]] = [
            # partial fija historia y origen de ESTA vuelta del bucle.
            ("naive_estacional", partial(modelos.naive_estacional, historia, origen, cfg)),
            ("media_movil_4", partial(modelos.media_movil, historia, origen, cfg)),
            ("holt_winters", partial(modelos.holt_winters, historia, origen, cfg)),
            ("lightgbm", partial(modelos.lightgbm, variables, origen, cfg)),
        ]
        for nombre, funcion in pasos:
            t0 = time.perf_counter()
            prev = funcion()
            prev = prev.assign(modelo=nombre, fecha_origen=origen, tipo=tipo, fold=fold)
            resultados.append(prev)
            log.info(
                "origen %s (%s %2d) %-16s %6.1f s",
                origen.date(),
                tipo,
                fold,
                nombre,
                time.perf_counter() - t0,
            )

    prev = pd.concat(resultados, ignore_index=True)
    for q in cfg.cuantiles:
        if columna_cuantil(q) not in prev:
            prev[columna_cuantil(q)] = pd.NA
    reales = semanal[CLAVES_SERIE + ["semana_inicio", "unidades"]].rename(
        columns={"unidades": "unidades_reales"}
    )
    prev = prev.merge(
        reales, on=CLAVES_SERIE + ["semana_inicio"], how="left", validate="many_to_one"
    )
    if prev.loc[prev.tipo == "backtest", "unidades_reales"].isna().any():
        raise ValueError("Hay previsiones de backtest sin venta real.")
    prev.loc[prev.tipo == "futuro", "unidades_reales"] = pd.NA

    columnas = (
        [
            "semana_inicio",
            "tienda_id",
            "sku_id",
            "modelo",
            "fecha_origen",
            "horizonte_semanas",
            "tipo",
            "fold",
        ]
        + [columna_cuantil(q) for q in cfg.cuantiles]
        + ["unidades_reales"]
    )
    prev = prev[columnas].astype({"tienda_id": str, "sku_id": str})
    return prev.sort_values(
        ["modelo", "tienda_id", "sku_id", "fecha_origen", "semana_inicio"]
    ).reset_index(drop=True)
