"""Punto de entrada: backtest completo, métricas y guardado de resultados.

Uso (desde la raíz del proyecto):
    python -m src.prevision.ejecutar_backtest
    python -m src.prevision.ejecutar_backtest --origenes 2   # prueba rápida
"""

import argparse
import logging

import pandas as pd

from src.prevision import backtest, metricas
from src.prevision.config import ConfigBacktest, columna_cuantil
from src.rutas import DATA_PROCESADO, OUTPUT_PREVISION

log = logging.getLogger(__name__)


def calcular_metricas(prev: pd.DataFrame, cfg: ConfigBacktest) -> dict[str, pd.DataFrame]:
    """Genera las tablas de métricas del backtest.

    Args:
        prev: Previsiones del backtest con valor real.
        cfg: Configuración del backtest.

    Returns:
        Diccionario nombre_tabla -> DataFrame.
    """
    bt = prev[prev.tipo == "backtest"].copy()
    bt["prev_p50"] = bt["prev_p50"].astype(float)
    bt["unidades_reales"] = bt["unidades_reales"].astype(float)
    sku = pd.read_parquet(DATA_PROCESADO / "sku_muestra.parquet")[["sku_id", "categoria"]]
    bt = bt.merge(sku, on="sku_id", how="left")
    lgb = bt[bt.modelo == "lightgbm"].copy()
    cols_q = {q: columna_cuantil(q) for q in cfg.cuantiles}
    lgb[list(cols_q.values())] = lgb[list(cols_q.values())].astype(float)
    return {
        "metricas_global": metricas.resumen_errores(bt, ["modelo"]),
        "metricas_por_horizonte": metricas.resumen_errores(bt, ["modelo", "horizonte_semanas"]),
        "metricas_por_categoria": metricas.resumen_errores(bt, ["modelo", "categoria"]),
        "metricas_por_tienda": metricas.resumen_errores(bt, ["modelo", "tienda_id"]),
        "metricas_por_origen": metricas.resumen_errores(bt, ["modelo", "fold", "fecha_origen"]),
        "metricas_por_serie": metricas.resumen_errores(bt, ["modelo", "tienda_id", "sku_id"]),
        "metricas_por_nivel": metricas.wape_por_nivel(
            bt,
            {
                "sku_tienda_semana": ["tienda_id", "sku_id"],
                "tienda_categoria_semana": ["tienda_id", "categoria"],
                "tienda_semana": ["tienda_id"],
                "total_semana": [],
            },
        ),
        "calibracion_lightgbm": metricas.calibracion_cuantiles(lgb, cols_q),
        "calibracion_lightgbm_por_horizonte": metricas.calibracion_cuantiles(
            lgb, cols_q, ["horizonte_semanas"]
        ),
    }


def main() -> None:
    """Lee los datos procesados, ejecuta el backtest y guarda resultados."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--origenes", type=int, default=None, help="Limitar nº de orígenes (pruebas)."
    )
    parser.add_argument(
        "--solo-metricas",
        action="store_true",
        help="Recalcular las métricas desde output/prevision/previsiones.parquet sin reentrenar.",
    )
    args = parser.parse_args()
    cfg = ConfigBacktest() if args.origenes is None else ConfigBacktest(n_origenes=args.origenes)

    if args.solo_metricas:
        prev = pd.read_parquet(OUTPUT_PREVISION / "previsiones.parquet")
    else:
        semanal = pd.read_parquet(DATA_PROCESADO / "ventas_semanales.parquet")
        calendario = pd.read_parquet(DATA_PROCESADO / "calendario_semanal.parquet")
        prev = backtest.ejecutar(semanal, calendario, cfg)
        OUTPUT_PREVISION.mkdir(parents=True, exist_ok=True)
        prev.to_parquet(OUTPUT_PREVISION / "previsiones.parquet", index=False)
    tablas = calcular_metricas(prev, cfg)
    for nombre, tabla in tablas.items():
        tabla.to_csv(OUTPUT_PREVISION / f"{nombre}.csv", index=False, float_format="%.4f")

    pd.set_option("display.width", 160)
    log.info(
        "Métricas globales (backtest, P50):\n%s",
        tablas["metricas_global"].round(3).to_string(index=False),
    )
    log.info(
        "WAPE por horizonte:\n%s",
        tablas["metricas_por_horizonte"]
        .pivot(index="horizonte_semanas", columns="modelo", values="wape")
        .round(3)
        .to_string(),
    )
    log.info(
        "WAPE por nivel de agregación:\n%s",
        tablas["metricas_por_nivel"]
        .pivot(index="nivel", columns="modelo", values="wape")
        .round(3)
        .to_string(),
    )
    log.info(
        "Calibración LightGBM:\n%s", tablas["calibracion_lightgbm"].round(3).to_string(index=False)
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    main()
