"""Los modelos de previsión semanal (naive estacional, media móvil, Holt-Winters y LightGBM).

Cada función recibe el histórico conocido en el origen y devuelve un DataFrame
con una fila por serie y semana objetivo: tienda_id, sku_id, semana_inicio,
horizonte_semanas y las columnas de previsión (prev_p50 y, en LightGBM, el
resto de cuantiles).
"""

import logging
import warnings

import lightgbm as lgb
import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from statsmodels.tsa.holtwinters import ExponentialSmoothing

from src.prevision.config import CLAVES_SERIE, ConfigBacktest, columna_cuantil, semanas_objetivo
from src.prevision.variables import lista_variables

log = logging.getLogger(__name__)


def _rejilla_objetivo(historia: pd.DataFrame, origen: pd.Timestamp, horizonte: int) -> pd.DataFrame:
    """Combinaciones serie x semana objetivo que hay que prever."""
    series = historia[CLAVES_SERIE].drop_duplicates()
    semanas = pd.DataFrame(
        {
            "semana_inicio": semanas_objetivo(origen, horizonte),
            "horizonte_semanas": range(1, horizonte + 1),
        }
    )
    return series.merge(semanas, how="cross")


# --------------------------------------------------------------------------- #
# 1) Naive estacional
# --------------------------------------------------------------------------- #
def naive_estacional(
    historia: pd.DataFrame, origen: pd.Timestamp, cfg: ConfigBacktest
) -> pd.DataFrame:
    """Previsión = ventas de la misma semana del año anterior.

    Es la referencia mínima: si un modelo no la mejora, no aporta. Con
    estacionalidad de 52 semanas, la semana objetivo t toma el valor de t-52
    (364 días antes, así coincide el día de la semana).

    Args:
        historia: Ventas semanales hasta el origen.
        origen: Domingo de origen.
        cfg: Configuración del backtest.

    Returns:
        Previsiones con la columna prev_p50.
    """
    rejilla = _rejilla_objetivo(historia, origen, cfg.horizonte)
    rejilla["semana_ref"] = rejilla.semana_inicio - pd.Timedelta(weeks=cfg.estacionalidad)
    ref = historia[CLAVES_SERIE + ["semana_inicio", "unidades"]].rename(
        columns={"semana_inicio": "semana_ref", "unidades": "prev_p50"}
    )
    out = rejilla.merge(ref, on=CLAVES_SERIE + ["semana_ref"], how="left").drop(
        columns="semana_ref"
    )
    # Si falta la semana del año anterior (no debería con la muestra elegida),
    # se usa la última semana conocida.
    ultima = (
        historia.sort_values("semana_inicio")
        .groupby(CLAVES_SERIE, observed=True)["unidades"]
        .last()
    )
    falta = out.prev_p50.isna()
    if falta.any():
        log.warning("naive_estacional: %d previsiones sin semana de referencia", falta.sum())
        out.loc[falta, "prev_p50"] = out.loc[falta].set_index(CLAVES_SERIE).index.map(ultima)
    return out


# --------------------------------------------------------------------------- #
# 1b) Media móvil de 4 semanas
# --------------------------------------------------------------------------- #
def media_movil(
    historia: pd.DataFrame, origen: pd.Timestamp, cfg: ConfigBacktest, semanas: int = 4
) -> pd.DataFrame:
    """Previsión = media de las últimas ``semanas`` semanas conocidas, igual para h=1..4.

    Es una referencia más exigente que el naive estacional: a nivel de SKU y semana
    el ruido pesa más que la estacionalidad anual, y promediar 4 semanas lo filtra.
    Sirve para medir cuánto aporta de verdad un modelo complejo.

    Args:
        historia: Ventas semanales hasta el origen.
        origen: Domingo de origen.
        cfg: Configuración del backtest.
        semanas: Ventana de la media.

    Returns:
        Previsiones con la columna prev_p50.
    """
    ultimas = (
        historia.sort_values("semana_inicio").groupby(CLAVES_SERIE, observed=True).tail(semanas)
    )
    media = (
        ultimas.groupby(CLAVES_SERIE, observed=True)["unidades"]
        .mean()
        .rename("prev_p50")
        .reset_index()
    )
    rejilla = _rejilla_objetivo(historia, origen, cfg.horizonte)
    return rejilla.merge(media, on=CLAVES_SERIE, how="left")


# --------------------------------------------------------------------------- #
# 2) Holt-Winters
# --------------------------------------------------------------------------- #
def _ajustar_hw(y: np.ndarray, horizonte: int, m: int) -> np.ndarray:
    """Ajusta Holt-Winters aditivo con tendencia amortiguada a una serie.

    Aditivo y no multiplicativo porque hay semanas con 0 ventas (el multiplicativo
    exige valores positivos). La tendencia amortiguada evita extrapolar subidas
    o bajadas recientes sin límite, que en SKU de venta lenta es peligroso.

    Args:
        y: Ventas semanales de la serie hasta el origen.
        horizonte: Semanas a prever.
        m: Periodo estacional.

    Returns:
        Previsiones no negativas para h=1..horizonte.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            # Inicialización heurística: estima los 52 índices estacionales
            # iniciales por descomposición en vez de optimizarlos (52 parámetros
            # más harían el ajuste muy lento e inestable).
            modelo = ExponentialSmoothing(
                y,
                trend="add",
                damped_trend=True,
                seasonal="add",
                seasonal_periods=m,
                initialization_method="heuristic",
            ).fit(optimized=True)
            prev = modelo.forecast(horizonte)
            if not np.all(np.isfinite(prev)):
                raise ValueError("previsión no finita")
        except Exception:  # noqa: BLE001 - cualquier fallo de ajuste cae al naive estacional
            prev = y[-m:][:horizonte] if len(y) >= m else np.repeat(y[-1], horizonte)
    return np.clip(prev, 0, None)


def holt_winters(
    historia: pd.DataFrame, origen: pd.Timestamp, cfg: ConfigBacktest, n_jobs: int = -1
) -> pd.DataFrame:
    """Holt-Winters (ETS aditivo) por serie, en paralelo.

    Args:
        historia: Ventas semanales hasta el origen.
        origen: Domingo de origen.
        cfg: Configuración del backtest.
        n_jobs: Procesos en paralelo (-1 = todos los núcleos).

    Returns:
        Previsiones con la columna prev_p50.
    """
    grupos = [
        (clave, g["unidades"].to_numpy(dtype=float))
        for clave, g in historia.sort_values("semana_inicio").groupby(CLAVES_SERIE, observed=True)
    ]
    previsiones = Parallel(n_jobs=n_jobs)(
        delayed(_ajustar_hw)(y, cfg.horizonte, cfg.estacionalidad) for _, y in grupos
    )
    semanas = semanas_objetivo(origen, cfg.horizonte)
    filas = [
        pd.DataFrame(
            {
                "tienda_id": clave[0],
                "sku_id": clave[1],
                "semana_inicio": semanas,
                "horizonte_semanas": range(1, cfg.horizonte + 1),
                "prev_p50": prev,
            }
        )
        for (clave, _), prev in zip(grupos, previsiones, strict=True)
    ]
    return pd.concat(filas, ignore_index=True)


# --------------------------------------------------------------------------- #
# 3) LightGBM
# --------------------------------------------------------------------------- #
PARAMS_LGB = {
    "n_estimators": 400,
    "learning_rate": 0.05,
    "num_leaves": 63,
    "min_child_samples": 50,
    "subsample": 0.8,
    "subsample_freq": 1,
    "colsample_bytree": 0.8,
    "reg_lambda": 1.0,
    "verbose": -1,
}


def lightgbm(
    variables_por_h: dict[int, pd.DataFrame], origen: pd.Timestamp, cfg: ConfigBacktest
) -> pd.DataFrame:
    """LightGBM global (todas las series en un modelo), uno por horizonte.

    Para cada horizonte h se entrenan modelos de regresión cuantílica (pérdida
    pinball), uno por cuantil. El cuantil 0,5 es la previsión puntual (prev_p50):
    minimiza el error absoluto, que es justo lo que mide el WAPE.

    Args:
        variables_por_h: Panel con variables para cada horizonte
            (salida de construir_variables).
        origen: Domingo de origen.
        cfg: Configuración del backtest.

    Returns:
        Previsiones con prev_p50, prev_p80, prev_p90 y prev_p95.
    """
    ultima_semana_conocida = origen - pd.Timedelta(days=6)
    resultados = []
    for h, df in variables_por_h.items():
        columnas = lista_variables(df)
        # Entrenamiento: semanas con venta real conocida en el origen y con un
        # año de historia (lag_52) para que las variables estén completas.
        entreno = df[
            (df.semana_inicio <= ultima_semana_conocida) & df.lag_52.notna() & df.unidades.notna()
        ]
        objetivo = origen + pd.Timedelta(days=1 + 7 * (h - 1))
        prueba = df[df.semana_inicio == objetivo]
        out = prueba[CLAVES_SERIE + ["semana_inicio"]].copy()
        out["horizonte_semanas"] = h
        for q in cfg.cuantiles:
            modelo = lgb.LGBMRegressor(
                objective="quantile", alpha=q, random_state=cfg.semilla, **PARAMS_LGB
            )
            modelo.fit(entreno[columnas], entreno["unidades"])
            out[columna_cuantil(q)] = modelo.predict(prueba[columnas])
        resultados.append(out)
    prev = pd.concat(resultados, ignore_index=True)
    return ordenar_cuantiles(prev, cfg.cuantiles)


def ordenar_cuantiles(prev: pd.DataFrame, cuantiles: tuple[float, ...]) -> pd.DataFrame:
    """Recorta a 0 y fuerza p50 <= p80 <= p90 <= p95.

    Cada cuantil se entrena por separado, así que a veces se "cruzan"; la
    política de pedido necesita que sean monótonos.

    Args:
        prev: Previsiones con columnas de cuantil.
        cuantiles: Cuantiles presentes.

    Returns:
        El mismo DataFrame con los cuantiles corregidos.
    """
    cols = [columna_cuantil(q) for q in sorted(cuantiles)]
    valores = np.clip(prev[cols].to_numpy(dtype=float), 0, None)
    prev[cols] = np.maximum.accumulate(valores, axis=1)
    return prev
