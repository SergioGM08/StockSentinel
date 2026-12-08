"""Recorta M5 al tamaño de un comercio pequeño y lo agrega a grano semanal.

Supuestos (documentados en docs/decisiones.md):
    * Tiendas CA_1, TX_1 y WI_1 (una por estado) y las 3 categorías de M5.
    * 500 SKU comunes a las tres tiendas (FOODS 200, HOUSEHOLD 200, HOBBIES 100),
      los de mayor facturación conjunta entre 2014-05-26 y 2015-05-24. Esa ventana
      es anterior al backtest, así que la selección no "mira" el periodo de test.
    * Solo SKU con precio publicado en las tres tiendas desde, como mínimo,
      2013-05-27: así todos tienen dos años de historia en el primer origen,
      que es lo mínimo para estimar una estacionalidad anual.
    * Semana de lunes a domingo; solo semanas completas (2011-01-31 a 2016-05-22).

Uso:
    python -m src.datos.preparar_m5
"""

import logging

import pandas as pd

from src.rutas import DATA_M5, DATA_PROCESADO

TIENDAS = ["CA_1", "TX_1", "WI_1"]
SKU_POR_CATEGORIA = {"FOODS": 200, "HOUSEHOLD": 200, "HOBBIES": 100}
INICIO_SELECCION, FIN_SELECCION = "2014-05-26", "2015-05-24"
PRECIO_DESDE = "2013-05-27"
PRIMER_LUNES, ULTIMO_DOMINGO = "2011-01-31", "2016-05-22"
# En M5, la columna d_1 corresponde al 2011-01-29.
FECHA_D1 = pd.Timestamp("2011-01-29")

log = logging.getLogger(__name__)


def cargar_m5() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Lee los tres CSV de M5 filtrando ya por tiendas y categorías.

    Returns:
        Tupla (ventas en formato largo, precios, calendario).
    """
    calendario = pd.read_csv(DATA_M5 / "calendar.csv", parse_dates=["date"])
    ventas = pd.read_csv(DATA_M5 / "sales_train_evaluation.csv")
    ventas = ventas[ventas.store_id.isin(TIENDAS) & ventas.cat_id.isin(SKU_POR_CATEGORIA)]
    precios = pd.read_csv(DATA_M5 / "sell_prices.csv")
    precios = precios[precios.store_id.isin(TIENDAS)]

    cols_dia = [c for c in ventas.columns if c.startswith("d_")]
    largo = ventas.melt(
        id_vars=["item_id", "dept_id", "cat_id", "store_id", "state_id"],
        value_vars=cols_dia,
        var_name="d",
        value_name="unidades",
    )
    # Se calcula la fecha a partir del índice del día porque no todas las copias
    # de calendar.csv traen la columna "d".
    largo["date"] = FECHA_D1 + pd.to_timedelta(largo.pop("d").str[2:].astype(int) - 1, unit="D")
    largo = largo.merge(calendario[["date", "wm_yr_wk"]], on="date")
    largo = largo.merge(precios, on=["store_id", "item_id", "wm_yr_wk"], how="left")
    return largo, precios, calendario


def seleccionar_sku(largo: pd.DataFrame) -> tuple[pd.Index, pd.Series]:
    """Elige los SKU de la muestra según facturación previa al backtest.

    Args:
        largo: Ventas diarias en formato largo con precio.

    Returns:
        Tupla (SKU elegidos, primera fecha con precio por tienda y SKU).
    """
    primer_precio = (
        largo.dropna(subset=["sell_price"]).groupby(["store_id", "item_id"])["date"].min()
    )
    # Un SKU es elegible si está a la venta en las tres tiendas desde PRECIO_DESDE.
    a_tiempo = (primer_precio <= pd.Timestamp(PRECIO_DESDE)).groupby("item_id").all()
    en_todas = primer_precio.groupby("item_id").size() == len(TIENDAS)
    elegibles = a_tiempo[a_tiempo & en_todas].index

    ventana = largo[
        largo.item_id.isin(elegibles) & largo.date.between(INICIO_SELECCION, FIN_SELECCION)
    ]
    facturacion = (
        (ventana.unidades * ventana.sell_price).groupby([ventana.cat_id, ventana.item_id]).sum()
    )
    ranking = facturacion.sort_values(ascending=False).reset_index(name="facturacion")
    ranking["puesto"] = ranking.groupby("cat_id").cumcount()
    elegidos = ranking.loc[ranking.puesto < ranking.cat_id.map(SKU_POR_CATEGORIA), "item_id"]
    return pd.Index(elegidos), primer_precio


def construir_diario(
    largo: pd.DataFrame, elegidos: pd.Index, primer_precio: pd.Series
) -> pd.DataFrame:
    """Filtra la muestra y limpia el tramo en que el SKU no estaba a la venta.

    Args:
        largo: Ventas diarias en formato largo con precio.
        elegidos: SKU de la muestra.
        primer_precio: Primera fecha con precio por (store_id, item_id).

    Returns:
        Ventas diarias con nombres de columna en español.
    """
    diario = largo[largo.item_id.isin(elegidos)].copy()
    # Antes del primer precio el artículo no existía en la tienda: esos ceros
    # no son demanda nula y sesgarían los modelos a la baja.
    inicio = primer_precio.rename("inicio").reset_index()
    diario = diario.merge(inicio, on=["store_id", "item_id"])
    diario = diario[diario.date >= diario.pop("inicio")]
    diario = diario[diario.date.between(PRIMER_LUNES, ULTIMO_DOMINGO)]
    diario = diario.sort_values(["store_id", "item_id", "date"])
    # Huecos sueltos de precio dentro de la vida del artículo: último precio conocido.
    diario["sell_price"] = diario.groupby(["store_id", "item_id"])["sell_price"].ffill()
    diario["importe"] = diario.unidades * diario.sell_price
    diario = diario.rename(
        columns={
            "date": "fecha",
            "store_id": "tienda_id",
            "state_id": "estado",
            "item_id": "sku_id",
            "dept_id": "departamento",
            "cat_id": "categoria",
            "sell_price": "precio_venta",
        }
    )
    return diario[
        [
            "fecha",
            "tienda_id",
            "estado",
            "sku_id",
            "departamento",
            "categoria",
            "unidades",
            "precio_venta",
            "importe",
        ]
    ].reset_index(drop=True)


def agregar_semanal(diario: pd.DataFrame) -> pd.DataFrame:
    """Agrega las ventas diarias a semanas de lunes a domingo.

    Args:
        diario: Salida de :func:`construir_diario`.

    Returns:
        Una fila por semana, tienda y SKU (solo semanas completas).
    """
    d = diario.assign(
        semana_inicio=diario.fecha - pd.to_timedelta(diario.fecha.dt.dayofweek, unit="D")
    )
    semanal = d.groupby(
        ["semana_inicio", "tienda_id", "estado", "sku_id", "departamento", "categoria"],
        as_index=False,
    ).agg(
        unidades=("unidades", "sum"),
        importe=("importe", "sum"),
        precio_venta=("precio_venta", "mean"),
        dias=("fecha", "nunique"),
    )
    # Una semana incompleta (inicio de vida del SKU) parecería una caída de demanda.
    semanal = semanal[semanal.dias == 7].drop(columns="dias")
    return semanal.sort_values(["tienda_id", "sku_id", "semana_inicio"]).reset_index(drop=True)


def calendario_semanal(calendario: pd.DataFrame) -> pd.DataFrame:
    """Resume eventos y días SNAP por semana, incluidas 4 semanas futuras.

    Los eventos y el calendario SNAP se publican con antelación, así que sí se
    pueden usar como variables de la semana objetivo sin fuga de datos.

    Args:
        calendario: calendar.csv de M5.

    Returns:
        Una fila por semana con n_eventos, nombres de evento y días SNAP por estado.
    """
    c = calendario[calendario.date >= PRIMER_LUNES].copy()
    c["semana_inicio"] = c.date - pd.to_timedelta(c.date.dt.dayofweek, unit="D")
    c["n_eventos"] = c[["event_name_1", "event_name_2"]].notna().sum(axis=1)
    cal = c.groupby("semana_inicio", as_index=False).agg(
        dias=("date", "nunique"),
        n_eventos=("n_eventos", "sum"),
        evento=("event_name_1", lambda s: "|".join(s.dropna().unique())),
        dias_snap_CA=("snap_CA", "sum"),
        dias_snap_TX=("snap_TX", "sum"),
        dias_snap_WI=("snap_WI", "sum"),
    )
    return cal[cal.dias == 7].drop(columns="dias").reset_index(drop=True)


def main() -> None:
    """Ejecuta la preparación completa y guarda los Parquet en data/procesado."""
    largo, _, calendario = cargar_m5()
    elegidos, primer_precio = seleccionar_sku(largo)
    diario = construir_diario(largo, elegidos, primer_precio)
    semanal = agregar_semanal(diario)
    cal_sem = calendario_semanal(calendario)
    sku = diario.groupby(["sku_id", "departamento", "categoria"], as_index=False).agg(
        precio_medio=("precio_venta", "mean")
    )
    cal_diario = calendario.rename(columns={"date": "fecha"})[
        [
            "fecha",
            "event_name_1",
            "event_type_1",
            "event_name_2",
            "event_type_2",
            "snap_CA",
            "snap_TX",
            "snap_WI",
        ]
    ]

    DATA_PROCESADO.mkdir(parents=True, exist_ok=True)
    diario.to_parquet(DATA_PROCESADO / "ventas_diarias.parquet", index=False)
    semanal.to_parquet(DATA_PROCESADO / "ventas_semanales.parquet", index=False)
    cal_sem.to_parquet(DATA_PROCESADO / "calendario_semanal.parquet", index=False)
    cal_diario.to_parquet(DATA_PROCESADO / "calendario_diario.parquet", index=False)
    sku.to_parquet(DATA_PROCESADO / "sku_muestra.parquet", index=False)

    claves = ["tienda_id", "sku_id"]
    ceros = semanal.assign(cero=semanal.unidades == 0).groupby(claves).cero.mean()
    log.info(
        "Series: %d | SKU: %d | filas semanales: %s",
        semanal.groupby(claves).ngroups,
        semanal.sku_id.nunique(),
        f"{len(semanal):,}",
    )
    log.info("Semanas con 0 ventas (mediana por serie): %.1f %%", 100 * ceros.median())


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    main()
