"""Comprobaciones del contrato antes de escribir las tablas.

Un fallo aqui se convierte en un informe de Power BI con totales erroneos que
nadie detecta, asi que se prefiere detener la exportacion.
"""

from itertools import pairwise

import pandas as pd

from src import supuestos


class ErrorContrato(Exception):
    """Las tablas no cumplen el contrato acordado con Power BI."""


def _sin_huerfanas(hecho: pd.DataFrame, nombre: str, dim: pd.DataFrame, clave: str) -> list[str]:
    """Devuelve errores si alguna clave del hecho no existe en la dimension."""
    if clave not in hecho:
        return []
    faltan = ~hecho[clave].isin(dim[clave]) | hecho[clave].isna()
    return (
        [f"{nombre}: {int(faltan.sum())} filas con {clave} sin dimension"] if faltan.any() else []
    )


def validar(tablas: dict[str, pd.DataFrame]) -> None:
    """Comprueba integridad referencial, rangos y orden de cuantiles.

    Args:
        tablas: Tablas por nombre de fichero.

    Raises:
        ErrorContrato: Con la lista de incumplimientos.
    """
    errores: list[str] = []
    dims = {
        "producto_key": tablas["dim_producto"],
        "tienda_key": tablas["dim_tienda"],
        "modelo_key": tablas["dim_modelo"],
        "politica_key": tablas["dim_politica"],
    }
    fechas = tablas["dim_fecha"].rename(columns={"fecha_key": "_k"})
    for nombre, df in tablas.items():
        if not nombre.startswith("fact_"):
            continue
        for clave, dim in dims.items():
            errores += _sin_huerfanas(df, nombre, dim, clave)
        for col in ("fecha_key", "semana_key", "fecha_pedido_key"):
            if col in df:
                errores += _sin_huerfanas(df.rename(columns={col: "_k"}), nombre, fechas, "_k")
        numericas = df.select_dtypes("number").drop(
            columns=[c for c in df if c.endswith("_key") or c == "stock_seguridad"], errors="ignore"
        )
        negativas = (numericas < 0).sum().sum()
        if negativas:
            errores.append(f"{nombre}: {int(negativas)} valores negativos")

    dias = pd.to_datetime(tablas["dim_fecha"]["fecha"])
    if (dias.diff().dropna() != pd.Timedelta(days=1)).any():
        errores.append("dim_fecha tiene huecos o duplicados")

    prev = tablas.get("fact_prevision")
    if prev is not None:
        cols = ["prev_p50", "prev_p80", "prev_p90", "prev_p95"]
        q = prev[cols]
        # Los cuantiles altos solo existen en lightgbm; se compara donde hay valor.
        for baja, alta in pairwise(cols):
            mal = (q[baja] > q[alta] + 1e-9).fillna(False)
            if mal.any():
                errores.append(f"fact_prevision: {int(mal.sum())} filas con {baja} > {alta}")
        futuro_con_real = (prev["tipo"] == "futuro") & prev["unidades_reales"].notna()
        if futuro_con_real.any():
            errores.append("fact_prevision: filas futuras con unidades_reales")

    if errores:
        raise ErrorContrato("\n".join(errores))


def control_objetivo(
    sim: pd.DataFrame,
    dim_producto: pd.DataFrame,
    dim_politica: pd.DataFrame,
    resumen: pd.DataFrame | None = None,
) -> dict[str, tuple[float, float]]:
    """Recalcula los KPI de la politica objetivo con las definiciones DAX.

    Es una segunda implementacion, independiente de ``src/politica/metricas``,
    hecha sobre las tablas ya exportadas y con las mismas formulas que las
    medidas de Power BI. Si coincide con el resumen de la politica, las
    claves, los costes y las definiciones estan bien.

    Definiciones (iguales que en la guia de Power BI):
        * Servicio de ciclo: % de filas con ``lanzado`` y ``demanda`` > 0 en
          las que ``unidades_perdidas`` = 0.
        * Stock medio: media semanal de sum(stock_medio * coste_unitario).
        * Coste total: sum(stock_medio * coste) * 25 % / 52 + margen perdido.

    Args:
        sim: fact_simulacion_stock ya con claves.
        dim_producto: Dimension producto (coste y precio de referencia).
        dim_politica: Dimension politica.
        resumen: KPI calculados por ``src/politica`` (resumen_politicas_test);
            si es None, el valor esperado queda en NaN.

    Returns:
        KPI -> (valor calculado aqui, valor esperado segun la politica).
    """
    clave = dim_politica.loc[dim_politica["es_objetivo"], "politica_key"].iloc[0]
    s = sim[sim["politica_key"] == clave].merge(
        dim_producto[["producto_key", "coste_unitario", "precio_medio"]], on="producto_key"
    )
    evaluable = s["lanzado"] & (s["demanda"] > 0)
    stock_valor = s["stock_medio"] * s["coste_unitario"]
    mantener = supuestos.coste_mantener_semana(stock_valor.sum())
    perdido = (s["unidades_perdidas"] * (s["precio_medio"] - s["coste_unitario"])).sum()
    calculado = {
        "servicio_ciclo": float((s.loc[evaluable, "unidades_perdidas"] == 0).mean()),
        "fill_rate": float(s["unidades_servidas"].sum() / s["demanda"].sum()),
        "stock_medio": float(stock_valor.groupby(s["semana_key"]).sum().mean()),
        "coste_total": float(mantener + perdido),
    }
    esperado = dict.fromkeys(calculado, float("nan"))
    if resumen is not None:
        fila = resumen.loc[resumen["politica_key"] == clave].iloc[0]
        esperado = {
            "servicio_ciclo": float(fila["servicio_ciclo"]),
            "fill_rate": float(fila["fill_rate"]),
            "stock_medio": float(fila["stock_medio_eur"]),
            "coste_total": float(fila["coste_total"]),
        }
    return {k: (v, esperado[k]) for k, v in calculado.items()}
