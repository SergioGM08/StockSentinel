"""Punto de entrada: ``python -m src.exportar.ejecutar``.

Lee datos procesados, previsiones y politica, construye el modelo en estrella
y escribe un Parquet por tabla en ``output/powerbi/``. Si aun no hay
previsiones, exporta el resto y avisa: asi Power BI puede montarse antes.
"""

import argparse
import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from src.exportar import config, dimensiones, hechos
from src.exportar.lectura import leer_tabla
from src.exportar.validacion import ErrorContrato, control_objetivo, validar


def _campeon(prev: pd.DataFrame | None) -> str:
    """Modelo con menor WAPE de P50 en backtest (o el de por defecto)."""
    if prev is None:
        return config.MODELO_CAMPEON_POR_DEFECTO
    bt = prev[prev["tipo"] == "backtest"]
    error = (bt["unidades_reales"] - bt["prev_p50"]).abs().groupby(bt["modelo"]).sum()
    wape = error / bt.groupby("modelo")["unidades_reales"].sum()
    return str(wape.idxmin())


def ejecutar(
    dir_procesado: Path, dir_prevision: Path, dir_politica: Path, dir_salida: Path
) -> dict[str, pd.DataFrame]:
    """Construye, valida y escribe todas las tablas.

    Args:
        dir_procesado: Carpeta con ventas, calendario y muestra de SKU.
        dir_prevision: Carpeta con previsiones.parquet.
        dir_politica: Carpeta con dim_politica, fact_pedido y fact_simulacion_stock.
        dir_salida: Carpeta destino.

    Returns:
        Las tablas escritas, por nombre.
    """
    ventas = leer_tabla(dir_procesado, "ventas_diarias")
    semanal = leer_tabla(dir_procesado, "ventas_semanales")
    calendario = leer_tabla(dir_procesado, "calendario_diario")
    sku = leer_tabla(dir_procesado, "sku_muestra")
    prev = leer_tabla(dir_prevision, "previsiones", obligatoria=False)
    dim_politica = leer_tabla(dir_politica, "dim_politica")
    sim = leer_tabla(dir_politica, "fact_simulacion_stock")
    ped = leer_tabla(dir_politica, "fact_pedido")

    d_tienda = dimensiones.dim_tienda(ventas)
    d_producto = dimensiones.dim_producto(sku, ventas, semanal)
    d_modelo = dimensiones.dim_modelo(_campeon(prev))
    # dim_fecha debe llegar hasta el domingo de la ultima semana prevista o pedida.
    ultimas = [
        pd.to_datetime(ventas["fecha"]).max(),
        pd.to_datetime(ped["fecha_pedido_key"].astype(str)).max() + pd.Timedelta(days=6),
    ]
    if prev is not None:
        ultimas.append(pd.to_datetime(prev["semana_inicio"]).max() + pd.Timedelta(days=6))
    d_fecha = dimensiones.dim_fecha(calendario, pd.to_datetime(ventas["fecha"]).min(), max(ultimas))

    tablas: dict[str, pd.DataFrame] = {
        "dim_fecha": d_fecha,
        "dim_producto": d_producto,
        "dim_tienda": d_tienda,
        "dim_modelo": d_modelo,
        "dim_politica": dim_politica,
        "fact_ventas": hechos.fact_ventas(ventas, d_producto, d_tienda),
        "fact_simulacion_stock": hechos.fact_simulacion_stock(sim, d_producto, d_tienda),
        "fact_pedido": hechos.fact_pedido(ped, d_producto, d_tienda, d_modelo),
    }
    if prev is not None:
        tablas["fact_prevision"] = hechos.fact_prevision(prev, d_producto, d_tienda, d_modelo)
    else:
        print("AVISO: no hay output/prevision/previsiones; se omite fact_prevision.")

    validar(tablas)
    resumen = leer_tabla(dir_politica, "resumen_politicas_test", obligatoria=False)
    control = control_objetivo(tablas["fact_simulacion_stock"], d_producto, dim_politica, resumen)
    distintos = []
    for kpi, (valor, esperado) in control.items():
        # Dos calculos independientes de lo mismo: deben coincidir al 0,1 %.
        estado = "OK" if abs(valor - esperado) <= 0.001 * abs(esperado) else "DIFERENTE"
        if estado != "OK":
            distintos.append(kpi)
        print(f"Control politica objetivo {kpi}: {valor:,.4f} (politica {esperado:,.4f}) {estado}")
    if distintos:
        raise ErrorContrato(
            f"Los KPI de Power BI no cuadran con la simulacion: {', '.join(distintos)}"
        )

    dir_salida.mkdir(parents=True, exist_ok=True)
    for nombre, df in tablas.items():
        df.to_parquet(dir_salida / f"{nombre}.parquet", index=False)
        print(f"{nombre}: {len(df):,} filas")
    meta = {
        "fecha_ejecucion": datetime.now().isoformat(timespec="seconds"),
        "ultima_venta": str(pd.to_datetime(ventas["fecha"]).max().date()),
        "tablas": {n: len(df) for n, df in tablas.items()},
        "modelo_campeon": d_modelo.loc[d_modelo["es_campeon"], "modelo"].iloc[0],
        # Cifras de control de la politica objetivo ("Servicio 95 %"): son las
        # que debe dar Power BI. Se mantiene el nombre control_p95 por
        # compatibilidad con ejecuciones anteriores.
        "politica_objetivo": dim_politica.loc[dim_politica["es_objetivo"], "etiqueta"].iloc[0],
        "control_p95": {k: v for k, (v, _) in control.items()},
    }
    (dir_salida / "_metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    return tablas


def main() -> None:
    """Lee rutas opcionales de la linea de comandos y ejecuta la exportacion."""
    parser = argparse.ArgumentParser(description="Exporta el modelo en estrella para Power BI.")
    parser.add_argument("--procesado", type=Path, default=config.DIR_PROCESADO)
    parser.add_argument("--prevision", type=Path, default=config.DIR_PREVISION)
    parser.add_argument("--politica", type=Path, default=config.DIR_POLITICA)
    parser.add_argument("--salida", type=Path, default=config.DIR_SALIDA)
    args = parser.parse_args()
    ejecutar(args.procesado, args.prevision, args.politica, args.salida)


if __name__ == "__main__":
    main()
