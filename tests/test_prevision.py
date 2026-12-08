"""Pruebas de las garantías clave del pipeline de previsión.

Ejecutar con: python -m pytest tests
"""

import numpy as np
import pandas as pd

from src.prevision import metricas
from src.prevision.modelos import ordenar_cuantiles
from src.prevision.variables import construir_variables


def _panel_sintetico(n_semanas: int = 120) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Dos series semanales aleatorias y un calendario vacío."""
    rng = np.random.default_rng(0)
    semanas = pd.date_range("2013-01-07", periods=n_semanas, freq="W-MON")
    filas = []
    for sku in ("A", "B"):
        filas.append(
            pd.DataFrame(
                {
                    "semana_inicio": semanas,
                    "tienda_id": "CA_1",
                    "estado": "CA",
                    "sku_id": sku,
                    "departamento": "FOODS_3",
                    "categoria": "FOODS",
                    "unidades": rng.poisson(10, n_semanas).astype(float),
                    "precio_venta": 2.0,
                    "importe": 0.0,
                }
            )
        )
    calendario = pd.DataFrame(
        {
            "semana_inicio": semanas,
            "n_eventos": 0,
            "evento": "",
            "dias_snap_CA": 0,
            "dias_snap_TX": 0,
            "dias_snap_WI": 0,
        }
    )
    return pd.concat(filas, ignore_index=True), calendario


def test_variables_sin_fuga_de_datos() -> None:
    """Cambiar ventas posteriores al origen no puede cambiar las variables de h semanas después."""
    panel, calendario = _panel_sintetico()
    h = 3
    origen_idx = 100  # última semana conocida (posición dentro de cada serie)
    objetivo = panel.semana_inicio.unique()[origen_idx + h]

    base = construir_variables(panel, calendario, h)
    alterado = panel.copy()
    semanas_futuras = panel.semana_inicio.unique()[origen_idx + 1 :]
    alterado.loc[alterado.semana_inicio.isin(semanas_futuras), "unidades"] = 9999.0
    modificado = construir_variables(alterado, calendario, h)

    cols = [c for c in base.columns if c not in ("unidades",)]
    a = base[base.semana_inicio == objetivo][cols].reset_index(drop=True)
    b = modificado[modificado.semana_inicio == objetivo][cols].reset_index(drop=True)
    pd.testing.assert_frame_equal(a, b)


def test_cuantiles_monotonos_y_no_negativos() -> None:
    """Tras ordenar, p50 <= p80 <= p90 <= p95 y ninguno es negativo."""
    prev = pd.DataFrame(
        {
            "prev_p50": [5.0, -1.0],
            "prev_p80": [4.0, 2.0],
            "prev_p90": [6.0, 1.0],
            "prev_p95": [5.5, 3.0],
        }
    )
    out = ordenar_cuantiles(prev, (0.5, 0.8, 0.9, 0.95)).to_numpy()
    assert (out >= 0).all()
    assert (np.diff(out, axis=1) >= 0).all()


def test_metricas_ejemplo_documentado() -> None:
    """Reproduce el ejemplo de docs/prevision.md: MAE 3,33, WAPE 33 %, sesgo -6,7 %."""
    df = pd.DataFrame({"g": 1, "unidades_reales": [10.0, 0.0, 20.0], "prev_p50": [12.0, 2.0, 14.0]})
    r = metricas.resumen_errores(df, ["g"]).iloc[0]
    assert np.isclose(r.mae, 10 / 3)
    assert np.isclose(r.wape, 10 / 30)
    assert np.isclose(r.sesgo, -2 / 30)


def test_wape_agregado_compensa_errores() -> None:
    """Al sumar dos series con errores opuestos, el WAPE agregado es 0."""
    df = pd.DataFrame(
        {
            "modelo": "m",
            "semana_inicio": pd.Timestamp("2016-01-04"),
            "sku_id": ["A", "B"],
            "unidades_reales": [10.0, 10.0],
            "prev_p50": [12.0, 8.0],
        }
    )
    r = metricas.wape_por_nivel(df, {"sku": ["sku_id"], "total": []}).set_index("nivel").wape
    assert np.isclose(r["sku"], 0.2)
    assert np.isclose(r["total"], 0.0)
