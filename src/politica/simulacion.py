"""Simulacion semanal del stock de una politica (R, S) con ventas perdidas.

Orden de los hechos cada lunes de la semana w:
    1. llega lo pedido el lunes anterior (plazo 1 semana);
    2. se calcula y emite el pedido: max(0, S - stock);
    3. durante la semana se vende lo que se pueda; lo que falta se pierde
       (en un supermercado el cliente compra otra cosa o se va).

Ademas del stock al final de la semana se calcula el STOCK MEDIO de la
semana, que es el que de verdad ocupa almacen y capital (ver
``stock_medio_semana``).
"""

from collections.abc import Callable

import numpy as np

from src.politica import config


def stock_medio_semana(disponible: np.ndarray, demanda: np.ndarray) -> np.ndarray:
    """Stock medio durante la semana suponiendo que la demanda llega uniforme.

    El lunes hay ``A`` unidades (``disponible``) y durante la semana se
    venden a ritmo constante ``d`` unidades por semana:

    * Si no hay rotura (``d <= A``), el stock baja en linea recta de ``A`` a
      ``A - d``; la media es el punto medio: ``A - d / 2``.
      Ejemplo: A = 10, d = 4 -> baja de 10 a 6, media 8.
    * Si hay rotura (``d > A``), el stock llega a 0 en la fraccion ``A / d`` de
      la semana y se queda en 0 el resto. La media es el area del triangulo
      dividida por la semana: ``A * (A / d) / 2 = A**2 / (2 d)``.
      Ejemplo: A = 4, d = 8 -> se agota a mitad de semana, media 1.

    Usar el stock del domingo por la noche (``stock_final``) infravalora el
    capital inmovilizado: en el ejemplo sin rotura daria 6 en vez de 8.

    Args:
        disponible: Stock al empezar la semana, ya con la recepcion del lunes.
        demanda: Demanda de la semana (0 si no hubo ventas o no estaba lanzado).

    Returns:
        Stock medio de la semana, mismas dimensiones que las entradas.
    """
    sin_rotura = disponible - demanda / 2
    with np.errstate(divide="ignore", invalid="ignore"):
        con_rotura = np.where(demanda > 0, disponible**2 / (2 * demanda), 0.0)
    return np.where(demanda <= disponible, sin_rotura, con_rotura)


def simular(
    demanda: np.ndarray,
    calcular_s: Callable[[int], np.ndarray],
    semanas: range,
    stock_inicial: np.ndarray,
) -> dict[str, np.ndarray]:
    """Simula todas las series a la vez.

    Args:
        demanda: Matriz [serie, semana] con la demanda real completa.
        calcular_s: Funcion que recibe el indice de semana y devuelve S.
        semanas: Indices de las semanas a simular (consecutivas).
        stock_inicial: Stock al empezar la primera semana.

    Returns:
        Diccionario de matrices [serie, semana simulada] con las columnas de
        fact_simulacion_stock, el nivel S aplicado, el stock medio de la
        semana y ``lanzado`` (True si el SKU ya estaba a la venta; antes de
        su primera venta la demanda es NaN y no cuenta para el servicio).
    """
    n, k = demanda.shape[0], len(semanas)
    plazo = config.PLAZO_SEMANAS
    en_camino = np.zeros((n, k + plazo + 1))
    stock = stock_inicial.astype(float).copy()
    nombres = [
        "stock_inicial",
        "recepcion",
        "demanda",
        "unidades_servidas",
        "unidades_perdidas",
        "stock_final",
        "pedido_emitido",
        "nivel_objetivo",
        "stock_disponible",
        "en_transito",
        "stock_medio",
        "lanzado",
    ]
    salida = {c: np.zeros((n, k)) for c in nombres}

    for i, t in enumerate(semanas):
        salida["stock_inicial"][:, i] = stock
        recibido = en_camino[:, i]
        stock = stock + recibido
        pendiente = en_camino[:, i + 1 :].sum(axis=1)
        s = np.nan_to_num(np.maximum(0, calcular_s(t)))
        # Se redondea hacia arriba: con SKU de 1-2 uds/semana, redondear hacia
        # abajo dejaria sistematicamente el stock por debajo del objetivo.
        pedido = np.maximum(0, np.ceil(s - stock - pendiente - 1e-9))
        en_camino[:, i + plazo] += pedido

        lanzado = ~np.isnan(demanda[:, t])
        d = np.nan_to_num(demanda[:, t])
        servido = np.minimum(stock, d)
        salida["recepcion"][:, i] = recibido
        salida["stock_disponible"][:, i] = stock
        salida["en_transito"][:, i] = pendiente
        salida["nivel_objetivo"][:, i] = s
        salida["pedido_emitido"][:, i] = pedido
        salida["demanda"][:, i] = d
        salida["unidades_servidas"][:, i] = servido
        salida["unidades_perdidas"][:, i] = d - servido
        salida["stock_medio"][:, i] = stock_medio_semana(stock, d)
        salida["lanzado"][:, i] = lanzado
        stock = stock - servido
        salida["stock_final"][:, i] = stock
    salida["lanzado"] = salida["lanzado"].astype(bool)
    return salida
