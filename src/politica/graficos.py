"""Graficos de la politica para la documentacion (docs/img).

Uso::

    python -m src.politica.graficos
"""

import json

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from src.politica import config  # noqa: E402

# Paleta categorica validada (daltonismo) y tintas de texto neutras.
COLORES = {
    "regla_simple": "#257de0",
    "normal": "#f47230",
    "cuantil_residuos": "#00b894",
    "regresion_cuantilica": "#6a4ce2",
}
MARCAS = {"regla_simple": "s", "normal": "^", "cuantil_residuos": "D", "regresion_cuantilica": "o"}
NOMBRES = {
    "regla_simple": "Regla simple (media 4 sem + colchón)",
    "normal": "Normal (previsión + z·σ)",
    "cuantil_residuos": "Cuantil de residuos",
    "regresion_cuantilica": "Regresión cuantílica (LightGBM)",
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


def frontera(barrido: pd.DataFrame, eleccion: dict) -> None:
    """Curva servicio de ciclo frente a stock medio en euros (test).

    Args:
        barrido: Resultados de todas las familias y parametros.
        eleccion: Parametros calibrados en validacion (de _metadata_politica.json).
    """
    d = barrido[(barrido.periodo == "test") & (barrido.categoria == "TODAS")]
    fig, ax = plt.subplots(figsize=(8.5, 5.2), dpi=150)
    for fam in COLORES:
        g = d[(d.familia == fam) & (d.servicio_ciclo >= 0.80)].sort_values("stock_medio_eur")
        ax.plot(
            g.stock_medio_eur / 1e3,
            g.servicio_ciclo * 100,
            color=COLORES[fam],
            lw=2,
            marker=MARCAS[fam],
            ms=6,
            mec="white",
            mew=1.5,
            label=NOMBRES[fam],
        )
    # Se marcan las dos politicas calibradas en validacion al 95 %.
    q = eleccion["cuantil_lightgbm_95"]
    c = eleccion["colchon_regla_simple_95"]
    p95 = d[(d.familia == "regresion_cuantilica") & (d.parametro.round(4) == round(q, 4))].iloc[0]
    rs = d[(d.familia == "regla_simple") & (d.parametro.round(4) == round(c, 4))].iloc[0]
    marcas = [
        (p95, f"LightGBM P{q * 100:g}\n(calibrado al 95 %)", -70, 25),
        (rs, f"Regla simple +{c:.0%}\n(calibrada al 95 %)", 40, -45),
    ]
    for fila, texto, dx, dy in marcas:
        punto = (fila.stock_medio_eur / 1e3, fila.servicio_ciclo * 100)
        ax.plot(*punto, marker="o", ms=13, mfc="none", mec=TEXTO, mew=1.2)
        ax.annotate(
            texto,
            punto,
            xytext=(dx, dy),
            textcoords="offset points",
            fontsize=9,
            color=TEXTO,
            ha="right" if dx < 0 else "left",
            arrowprops={"arrowstyle": "-", "color": TEXTO_2, "lw": 0.8},
        )
    ax.axhline(95, color="#999999", lw=0.8, ls="--")
    ax.text(255, 95.3, "objetivo 95 %", ha="right", va="bottom", fontsize=9, color=TEXTO_2)
    ax.set_xlabel("Stock medio inmovilizado (miles de $, a coste)")
    ax.set_ylabel("Servicio de ciclo (%)")
    ax.set_ylim(80, 100.5)
    # La regla simple sigue hasta ~470 k$; se corta para que se lea la zona
    # del objetivo, que es donde se comparan las politicas.
    ax.set_xlim(40, 260)
    ax.grid(axis="y", color=REJILLA, lw=0.8)
    ax.legend(frameon=False, loc="lower right", fontsize=9)
    ax.set_title(
        "Mismo servicio con menos stock: más arriba y a la izquierda es mejor",
        loc="left",
        fontsize=11,
        color=TEXTO,
    )
    fig.text(
        0.01,
        0.005,
        "Servicio de ciclo = % de semanas con demanda sin ninguna unidad perdida. "
        "Stock = stock medio de la semana a coste.\nSimulación semanal mayo 2015 – mayo 2016, "
        "1.500 series (3 tiendas × 500 SKU de M5). Plazo 1 semana, pedido cada lunes.",
        fontsize=7.5,
        color=TEXTO_2,
    )
    # Margenes fijos: tight_layout se descoloca con las anotaciones.
    fig.subplots_adjust(left=0.08, right=0.98, top=0.93, bottom=0.18)
    fig.savefig(config.DIR_FIGURAS / "politica_frontera.png")


def costes(resumen: pd.DataFrame) -> None:
    """Barras apiladas de coste anual por politica exportada.

    Args:
        resumen: KPI de test de las politicas de Power BI.
    """
    r = resumen.iloc[::-1]
    fig, ax = plt.subplots(figsize=(8.5, 3.8), dpi=150)
    y = range(len(r))
    ax.barh(
        y,
        r.coste_mantenimiento / 1e3,
        height=0.6,
        color="#257de0",
        edgecolor="white",
        linewidth=2,
        label="Mantener stock",
    )
    ax.barh(
        y,
        r.margen_perdido / 1e3,
        left=r.coste_mantenimiento / 1e3,
        height=0.6,
        color="#f47230",
        edgecolor="white",
        linewidth=2,
        label="Margen perdido por roturas",
    )
    ax.set_yticks(list(y), r.etiqueta)
    for yi, tot in zip(y, r.coste_total / 1e3, strict=True):
        ax.text(
            tot + 4,
            yi,
            f"{tot:,.1f} k$".replace(",", "X").replace(".", ",").replace("X", "."),
            va="center",
            fontsize=9,
            color=TEXTO,
        )
    ax.set_xlabel("Coste anual simulado (miles de $)")
    ax.grid(axis="x", color=REJILLA, lw=0.8)
    ax.legend(frameon=False, loc="lower right", fontsize=9)
    ax.set_title("Coste total por política (año de test)", loc="left", fontsize=11, color=TEXTO)
    fig.tight_layout()
    fig.savefig(config.DIR_FIGURAS / "politica_costes.png")


def main() -> None:
    """Genera todos los graficos a partir de las salidas de ``ejecutar``."""
    estilo()
    config.DIR_FIGURAS.mkdir(parents=True, exist_ok=True)
    meta = json.loads((config.DIR_SALIDA / "_metadata_politica.json").read_text(encoding="utf-8"))
    frontera(pd.read_csv(config.DIR_SALIDA / "barrido_politicas.csv"), meta["eleccion_validacion"])
    costes(pd.read_csv(config.DIR_SALIDA / "resumen_politicas_test.csv"))


if __name__ == "__main__":
    main()
