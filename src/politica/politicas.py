"""Nivel objetivo S de cada politica ("pedir hasta S").

Todas las politicas son de revision periodica (R, S): cada lunes se mira el
stock y se pide lo que falta para llegar a S::

    cantidad = max(0, S - stock disponible - pedidos en transito)

S tiene que cubrir la demanda hasta que llegue el SIGUIENTE pedido, es decir
plazo + periodo de revision = 2 semanas. Lo unico que cambia entre politicas
es como se calcula S, y por tanto el stock de seguridad (S - prevision).
"""

import warnings

import numpy as np
from scipy.stats import norm

from src.politica import config
from src.politica import previsores as prev
from src.politica.datos import DatosSemanales


def s_regla_simple(datos: DatosSemanales, t: int, colchon: float) -> np.ndarray:
    """Regla de tendero: prevision de 2 semanas + un % fijo de colchon.

    El colchon es igual para todos los SKU, aunque unos sean muy estables y
    otros muy erraticos: por eso sobra stock en unos y falta en otros.

    Args:
        datos: Muestra semanal.
        t: Lunes de decision.
        colchon: Porcentaje extra (0,2 = 20 %).

    Returns:
        Vector [serie] con S.
    """
    return prev.prevision_puntual(datos, t) * (1 + colchon)


def s_normal(datos: DatosSemanales, t: int, alfa: float) -> np.ndarray:
    """Formula de manual: prevision + z(alfa) * sigma del error de cada serie.

    Supone que el error sigue una normal; con demanda intermitente (muchas
    semanas a cero) la cola real es mas larga y el supuesto falla.

    Args:
        datos: Muestra semanal.
        t: Lunes de decision.
        alfa: Nivel de servicio objetivo (cuantil).

    Returns:
        Vector [serie] con S.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        sigma = np.nanstd(prev.errores_historicos(datos, t), axis=1)
    return prev.prevision_puntual(datos, t) + norm.ppf(alfa) * sigma


def s_cuantil_residuos(
    datos: DatosSemanales, t: int, alfas: list[float]
) -> dict[float, np.ndarray]:
    """Prevision + cuantil empirico del error de las ultimas 104 semanas.

    No supone ninguna distribucion: si en los dos ultimos anos la demanda
    supero a la prevision en mas de X unidades solo el 5 % de las veces, el
    stock de seguridad para un 95 % es X.

    Args:
        datos: Muestra semanal.
        t: Lunes de decision.
        alfas: Cuantiles a calcular de una vez (ahorra recalcular errores).

    Returns:
        Diccionario alfa -> vector [serie] con S.
    """
    errores = prev.errores_historicos(datos, t)
    base = prev.prevision_puntual(datos, t)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        cuantiles = np.nanquantile(errores, alfas, axis=1)
    return {a: base + q for a, q in zip(alfas, cuantiles, strict=True)}


def coste_critico() -> float:
    """Cuantil optimo teorico segun la formula del vendedor de periodicos.

    Pedir una unidad de mas cuesta mantenerla una semana (Co); quedarse corto
    cuesta el margen (Cu). El optimo es servir hasta el cuantil
    Cu / (Cu + Co). Como ambos costes son proporcionales al precio, sale el
    mismo cuantil para todos los SKU.

    Returns:
        Cuantil optimo teorico.
    """
    cu, co = config.PCT_VENTA_PERDIDA, config.PCT_MANTENER_SEMANA
    return cu / (cu + co)
