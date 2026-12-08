"""KPI de una simulacion, con las mismas definiciones que Power BI.

* Nivel de servicio de ciclo = % de semanas CON DEMANDA (y con el SKU ya
  lanzado) en las que no se pierde ninguna unidad. Las semanas sin demanda
  no cuentan: en ellas es imposible tener rotura y solo inflarian la cifra.
* Fill rate = unidades servidas / unidades demandadas.
* Stock medio = media semanal del valor a coste del stock medio de la semana
  (no del stock del domingo; ver ``simulacion.stock_medio_semana``).
* Coste de mantenimiento = stock medio de cada semana * coste * 25 % / 52.
* Margen perdido = unidades_perdidas * (precio_medio - coste_unitario).
"""

import numpy as np
import pandas as pd

from src.supuestos import coste_mantener_semana


def semanas_evaluables(sim: dict[str, np.ndarray]) -> np.ndarray:
    """Mascara de semanas-serie que cuentan para el servicio de ciclo.

    Args:
        sim: Salida de ``simular``.

    Returns:
        Matriz booleana [serie, semana]: SKU lanzado y demanda > 0.
    """
    return sim["lanzado"] & (sim["demanda"] > 0)


def kpis(
    sim: dict[str, np.ndarray], series: pd.DataFrame, filtro: np.ndarray | None = None
) -> dict[str, float]:
    """Resume una simulacion.

    Args:
        sim: Salida de ``simular``.
        series: Atributos de serie con precio_medio y coste_unitario.
        filtro: Mascara booleana de series a incluir (p. ej. una categoria).

    Returns:
        Diccionario de KPI agregados.
    """
    m = np.ones(len(series), bool) if filtro is None else filtro
    coste = series["coste_unitario"].to_numpy()[m, None]
    margen = series["precio_medio"].to_numpy()[m, None] - coste
    dem, serv = sim["demanda"][m], sim["unidades_servidas"][m]
    perd, medio = sim["unidades_perdidas"][m], sim["stock_medio"][m]
    evaluable = semanas_evaluables(sim)[m]
    semanas = dem.shape[1]
    valor_medio = medio * coste
    mantener = coste_mantener_semana(valor_medio.sum())
    perdido = (perd * margen).sum()
    return {
        "fill_rate": serv.sum() / dem.sum(),
        "servicio_ciclo": (perd[evaluable] == 0).mean(),
        "semanas_evaluadas": int(evaluable.sum()),
        "unidades_perdidas": perd.sum(),
        "stock_medio_eur": valor_medio.sum() / semanas,
        "semanas_cobertura": medio.sum() / dem.sum(),
        "coste_mantenimiento": mantener,
        "margen_perdido": perdido,
        "coste_total": mantener + perdido,
    }
