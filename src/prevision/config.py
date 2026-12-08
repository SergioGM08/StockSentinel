"""Parámetros del backtest y de los modelos.

Todo lo que es una decisión de diseño revisable vive aquí para poder cambiarlo
sin tocar la lógica (y para que quede a la vista en una entrevista).
"""

from dataclasses import dataclass, field

import pandas as pd

CLAVES_SERIE = ["tienda_id", "sku_id"]
MODELOS = ("naive_estacional", "media_movil_4", "holt_winters", "lightgbm")


@dataclass(frozen=True)
class ConfigBacktest:
    """Configuración del backtest con origen rodante.

    Attributes:
        horizonte: Semanas que se prevén desde cada origen (pedido semanal con
            plazo de 1 semana: 4 semanas dan margen para planificar).
        primer_origen: Domingo del primer origen. Es el último día "conocido".
        paso_semanas: Semanas entre orígenes. Igual al horizonte para que cada
            semana del periodo de test se prevea exactamente una vez.
        n_origenes: Número de orígenes de backtest (13 x 4 = 52 semanas: un año
            completo, con Navidad y Acción de Gracias incluidas).
        estacionalidad: Periodo estacional en semanas (anual).
        cuantiles: Cuantiles que se exportan para la política de pedido.
        semilla: Semilla para que LightGBM sea reproducible.
    """

    horizonte: int = 4
    primer_origen: str = "2015-05-24"
    paso_semanas: int = 4
    n_origenes: int = 13
    estacionalidad: int = 52
    cuantiles: tuple[float, ...] = field(default=(0.5, 0.8, 0.9, 0.95))
    semilla: int = 42

    def origenes(self) -> list[pd.Timestamp]:
        """Devuelve los domingos de origen del backtest."""
        inicio = pd.Timestamp(self.primer_origen)
        return [inicio + pd.Timedelta(weeks=self.paso_semanas * k) for k in range(self.n_origenes)]


def columna_cuantil(q: float) -> str:
    """Nombre de la columna de un cuantil, p. ej. 0.9 -> 'prev_p90'."""
    return f"prev_p{round(q * 100)}"


def semanas_objetivo(origen: pd.Timestamp, horizonte: int) -> list[pd.Timestamp]:
    """Lunes de las semanas que se prevén desde un origen (domingo).

    Args:
        origen: Domingo, último día con datos conocidos.
        horizonte: Número de semanas a prever.

    Returns:
        Lista con el lunes de cada semana objetivo, de h=1 a h=horizonte.
    """
    return [origen + pd.Timedelta(days=1 + 7 * (h - 1)) for h in range(1, horizonte + 1)]
