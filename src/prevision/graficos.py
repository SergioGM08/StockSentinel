"""Gráfico de la comparación de modelos de previsión para la documentación (docs/img).

Uso::

    python -m src.prevision.graficos
"""

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from src.rutas import OUTPUT_PREVISION, RAIZ  # noqa: E402

DIR_FIGURAS = RAIZ / "docs" / "img"

# Mismo estilo que src/politica/graficos.py: LightGBM en morado y el resto en gris,
# para que el ojo vaya al modelo elegido; la media móvil, más oscura, es la referencia.
ORDEN = ["naive_estacional", "holt_winters", "media_movil_4", "lightgbm"]
NOMBRES = {
    "naive_estacional": "Naive\nestacional",
    "holt_winters": "Holt-Winters",
    "media_movil_4": "Media móvil\n4 semanas",
    "lightgbm": "LightGBM",
}
COLORES = {
    "naive_estacional": "#c4c4c4",
    "holt_winters": "#c4c4c4",
    "media_movil_4": "#8a8a8a",
    "lightgbm": "#6a4ce2",
}
TEXTO, TEXTO_2, REJILLA = "#191919", "#666666", "#e5e5e5"


def estilo() -> None:
    """Aplica un estilo sobrio: ejes y rejilla en segundo plano."""
    plt.rcParams.update(
        {
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.edgecolor": "#999999",
            "axes.labelcolor": TEXTO,
            "xtick.color": TEXTO_2,
            "ytick.color": TEXTO_2,
        }
    )


def pct(valor: float) -> str:
    """Formatea una fracción como porcentaje con coma decimal (0,306 -> '30,6 %')."""
    return f"{valor * 100:.1f} %".replace(".", ",")


def modelos(global_: pd.DataFrame, horizonte: pd.DataFrame) -> None:
    """WAPE por modelo (barras) y según la antelación (líneas), en el año de test.

    Args:
        global_: Métricas globales por modelo (metricas_global.csv).
        horizonte: Métricas por modelo y horizonte (metricas_por_horizonte.csv).
    """
    g = global_.set_index("modelo").loc[ORDEN]
    referencia = g.loc["media_movil_4", "wape"]
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(10, 4.6), dpi=150, gridspec_kw={"width_ratios": [1, 1.1]}
    )

    # Barras: WAPE global y diferencia frente a la media móvil.
    x = range(len(ORDEN))
    ax1.bar(x, g.wape * 100, width=0.6, color=[COLORES[m] for m in ORDEN])
    for xi, modelo in zip(x, ORDEN, strict=True):
        wape = g.loc[modelo, "wape"]
        cambio = wape / referencia - 1
        nota = (
            "referencia" if modelo == "media_movil_4" else f"{cambio * 100:+.0f} % vs\nmedia móvil"
        )
        negrita = "bold" if modelo == "lightgbm" else "normal"
        ax1.text(
            xi, wape * 100 + 1.2, pct(wape), ha="center", fontsize=10, color=TEXTO, weight=negrita
        )
        ax1.text(xi, wape * 100 + 4.4, nota, ha="center", fontsize=8, color=TEXTO_2)
    ax1.set_xticks(list(x), [NOMBRES[m] for m in ORDEN])
    ax1.set_ylabel("WAPE (%) · menos es mejor")
    ax1.set_ylim(0, 70)
    ax1.grid(axis="y", color=REJILLA, lw=0.8)
    ax1.set_axisbelow(True)
    ax1.set_title("Error de cada modelo", loc="left", fontsize=11, color=TEXTO)

    # Líneas: cómo crece el error al prever con más antelación.
    for modelo in ORDEN:
        h = horizonte[horizonte.modelo == modelo].sort_values("horizonte_semanas")
        es_lgb = modelo == "lightgbm"
        ax2.plot(
            h.horizonte_semanas,
            h.wape * 100,
            color=COLORES[modelo],
            lw=2.6 if es_lgb else 1.8,
            marker="o",
            ms=6,
            mec="white",
            mew=1.5,
            zorder=3 if es_lgb else 2,
        )
        ultimo = h.iloc[-1]
        ax2.text(
            4.12,
            ultimo.wape * 100,
            NOMBRES[modelo].split("\n")[0]
            if modelo == "media_movil_4"
            else NOMBRES[modelo].replace("\n", " "),
            va="center",
            fontsize=9,
            color="#6a4ce2" if es_lgb else TEXTO_2,
            weight="bold" if es_lgb else "normal",
        )
    ax2.set_xticks([1, 2, 3, 4], ["1 semana", "2 semanas", "3 semanas", "4 semanas"])
    ax2.set_xlim(0.8, 5.1)
    ax2.set_ylim(20, 60)
    ax2.set_xlabel("Antelación de la previsión")
    ax2.grid(axis="y", color=REJILLA, lw=0.8)
    ax2.set_title("Error según la antelación", loc="left", fontsize=11, color=TEXTO)

    fig.text(
        0.01,
        0.01,
        "WAPE = Σ |previsión P50 − real| / Σ real, por producto, tienda y semana. "
        "Backtest con 13 orígenes (mayo 2015 – mayo 2016),\n1.500 series (3 tiendas × 500 SKU "
        "de M5); cada origen solo usa datos anteriores.",
        fontsize=7.5,
        color=TEXTO_2,
    )
    fig.subplots_adjust(left=0.07, right=0.98, top=0.92, bottom=0.2, wspace=0.18)
    fig.savefig(DIR_FIGURAS / "prevision_modelos.png")


def main() -> None:
    """Genera el gráfico a partir de las métricas del backtest."""
    estilo()
    DIR_FIGURAS.mkdir(parents=True, exist_ok=True)
    modelos(
        pd.read_csv(OUTPUT_PREVISION / "metricas_global.csv"),
        pd.read_csv(OUTPUT_PREVISION / "metricas_por_horizonte.csv"),
    )


if __name__ == "__main__":
    main()
