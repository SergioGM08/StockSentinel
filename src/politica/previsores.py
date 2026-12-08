"""Prevision de la demanda de las proximas 2 semanas: punto y cuantiles.

En cada lunes ``t`` se conocen las ventas hasta la semana ``t-1``. La
cantidad que hay que prever es la demanda TOTAL de las semanas ``t`` y
``t+1`` (plazo + revision), porque es lo que el stock tiene que aguantar
hasta que llegue el siguiente pedido.

Se usan tres formas de obtener un cuantil de esa demanda:

* Normal: prevision puntual + z * desviacion tipica del error.
* Cuantil de residuos: prevision puntual + cuantil empirico del error.
* Regresion cuantilica (LightGBM): un modelo que predice directamente el
  cuantil a partir de variables de la serie y del calendario.
"""

import warnings

import lightgbm as lgb
import numpy as np
import pandas as pd

from src.politica import config
from src.politica.datos import DatosSemanales

H = config.SEMANAS_PROTECCION


def demanda_futura(datos: DatosSemanales, t: int) -> np.ndarray:
    """Demanda real de las semanas t .. t+H-1 (lo que habia que cubrir).

    Args:
        datos: Muestra semanal.
        t: Indice de la semana de decision.

    Returns:
        Vector [serie] con la demanda total del horizonte de proteccion.
    """
    return datos.demanda[:, t : t + H].sum(axis=1)


def prevision_puntual(datos: DatosSemanales, t: int) -> np.ndarray:
    """Media de las ultimas 4 semanas multiplicada por el horizonte.

    Es deliberadamente simple: la misma prevision la usan la regla simple y
    los metodos de cuantiles, asi la comparacion aisla el efecto de COMO se
    calcula el stock de seguridad. Con grano semanal y SKU de poco volumen la
    estacionalidad anual aporta poco frente al ruido (ver hilo de prevision).

    Args:
        datos: Muestra semanal.
        t: Indice de la semana de decision.

    Returns:
        Vector [serie] con la demanda prevista para H semanas.
    """
    # Antes del lanzamiento la ventana es toda NaN: el NaN resultante es
    # correcto (no hay prevision) y el aviso de numpy solo mete ruido.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmean(datos.demanda[:, t - 4 : t], axis=1) * H


def errores_historicos(datos: DatosSemanales, t: int) -> np.ndarray:
    """Errores (real - prevision) disponibles en el lunes t.

    Solo se usan horizontes que ya han terminado antes de t: el error del
    origen s necesita la demanda de s y s+1, conocida si s+1 <= t-1.

    Args:
        datos: Muestra semanal.
        t: Indice de la semana de decision.

    Returns:
        Matriz [serie, origen] con los errores de la ventana movil (NaN si
        el SKU no estaba a la venta).
    """
    ultimo = t - H  # ultimo origen cuyo horizonte ya se conoce
    primero = max(4, ultimo - config.VENTANA_RESIDUOS + 1)
    return np.stack(
        [
            demanda_futura(datos, s) - prevision_puntual(datos, s)
            for s in range(primero, ultimo + 1)
        ],
        axis=1,
    )


# ------------------------------------------------------- regresion cuantilica
NOMBRES_VARIABLES = [
    "prevision_puntual",
    "media_8",
    "media_13",
    "ultima_semana",
    "desv_8",
    "pct_semanas_cero_13",
    "mismo_periodo_ano_pasado",
    "precio_ultimo",
    "precio_relativo_13",
    "eventos_horizonte",
    "dias_snap_horizonte",
    "semana_del_ano",
    "tienda",
    "departamento",
    "categoria",
]
CATEGORICAS = ["tienda", "departamento", "categoria"]


def variables(datos: DatosSemanales, t: int) -> pd.DataFrame:
    """Construye las variables del modelo en el lunes t (sin fuga de datos).

    Todo sale de semanas anteriores a t, salvo el calendario de eventos y
    dias SNAP del horizonte, que se conoce de antemano.

    Args:
        datos: Muestra semanal.
        t: Indice de la semana de decision (puede ser una semana futura).

    Returns:
        DataFrame [serie, variable].
    """
    d = datos.demanda
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        lunes = datos.semanas[0] + pd.Timedelta(weeks=t)
        horizonte = pd.date_range(lunes, periods=H, freq="7D")
        cal = datos.calendario.drop(columns="evento").reindex(horizonte).fillna(0)
        snap = np.array([cal[f"dias_snap_{e}"].sum() for e in datos.series["estado"]])
        precio_ult = datos.precio[:, min(t, d.shape[1]) - 1]
        x = pd.DataFrame(
            {
                "prevision_puntual": prevision_puntual(datos, t),
                "media_8": np.nanmean(d[:, t - 8 : t], axis=1),
                "media_13": np.nanmean(d[:, t - 13 : t], axis=1),
                "ultima_semana": d[:, t - 1],
                "desv_8": np.nanstd(d[:, t - 8 : t], axis=1),
                "pct_semanas_cero_13": np.nanmean(d[:, t - 13 : t] == 0, axis=1),
                "mismo_periodo_ano_pasado": d[:, t - 52 : t - 52 + H].sum(axis=1),
                "precio_ultimo": precio_ult,
                "precio_relativo_13": precio_ult / np.nanmean(datos.precio[:, t - 13 : t], axis=1),
                "eventos_horizonte": cal["n_eventos"].sum(),
                "dias_snap_horizonte": snap,
                "semana_del_ano": lunes.isocalendar().week,
            }
        )
    for c in CATEGORICAS:
        col = {"tienda": "tienda_id"}.get(c, c)
        x[c] = pd.Categorical(datos.series[col])
    return x


def tabla_entrenamiento(
    datos: DatosSemanales, desde: int, hasta: int
) -> tuple[pd.DataFrame, np.ndarray]:
    """Apila variables y objetivo para los lunes desde..hasta (incluidos).

    El objetivo es el RESIDUO sobre la prevision puntual: asi el modelo
    aprende cuanto suele desviarse la demanda segun el contexto, en vez de
    tener que aprender el nivel de cada SKU desde cero.

    Args:
        datos: Muestra semanal.
        desde: Primer lunes de entrenamiento.
        hasta: Ultimo lunes; su horizonte debe ser conocido (hasta+H-1 < test).

    Returns:
        Tupla (X, y) sin filas de semanas anteriores al lanzamiento.
    """
    xs, ys = [], []
    for t in range(desde, hasta + 1):
        y = demanda_futura(datos, t) - prevision_puntual(datos, t)
        ok = ~np.isnan(y) & ~np.isnan(datos.demanda[:, t - 52])
        xs.append(variables(datos, t)[ok])
        ys.append(y[ok])
    return pd.concat(xs, ignore_index=True), np.concatenate(ys)


def entrenar_cuantil(x: pd.DataFrame, y: np.ndarray, alfa: float) -> lgb.LGBMRegressor:
    """Entrena un LightGBM con perdida cuantilica (pinball) para el cuantil alfa.

    La perdida pinball penaliza alfa por unidad que el modelo se queda corto y
    (1 - alfa) por unidad que se pasa; su minimo es justo el cuantil alfa.

    Args:
        x: Variables.
        y: Residuo objetivo.
        alfa: Cuantil a estimar (0-1).

    Returns:
        Modelo entrenado.
    """
    modelo = lgb.LGBMRegressor(
        objective="quantile",
        alpha=alfa,
        n_estimators=300,
        learning_rate=0.05,
        num_leaves=31,
        min_child_samples=100,
        subsample=0.8,
        subsample_freq=1,
        colsample_bytree=0.8,
        random_state=config.SEMILLA,
        verbose=-1,
        # Resultados identicos entre ejecuciones (reproducibilidad).
        deterministic=True,
        force_row_wise=True,
    )
    modelo.fit(x, y)
    return modelo


def predecir_cuantil(modelo: lgb.LGBMRegressor, x: pd.DataFrame) -> np.ndarray:
    """Cuantil de la demanda a H semanas = prevision puntual + residuo previsto.

    Args:
        modelo: Modelo cuantilico entrenado.
        x: Variables del lunes de decision.

    Returns:
        Vector [serie] con el cuantil de demanda, recortado a >= 0.
    """
    return np.maximum(0, x["prevision_puntual"].to_numpy() + modelo.predict(x))
