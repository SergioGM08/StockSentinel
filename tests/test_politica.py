"""Pruebas de las correcciones de la simulacion de la politica de pedido."""

import numpy as np
import pandas as pd
import pytest

from src.politica.comparacion import calibrar, interpolar_a_servicio
from src.politica.metricas import kpis
from src.politica.simulacion import simular, stock_medio_semana
from src.supuestos import precio_referencia


def test_stock_medio_sin_rotura_es_el_punto_medio():
    # Hay 10, se venden 4: el stock baja de 10 a 6, media 8.
    assert stock_medio_semana(np.array([10.0]), np.array([4.0]))[0] == pytest.approx(8)


def test_stock_medio_con_rotura_es_el_triangulo():
    # Hay 4 y se piden 8: se agota a mitad de semana, media 4 * 0,5 / 2 = 1.
    assert stock_medio_semana(np.array([4.0]), np.array([8.0]))[0] == pytest.approx(1)


def test_stock_medio_sin_demanda_es_el_disponible():
    assert stock_medio_semana(np.array([5.0, 0.0]), np.array([0.0, 0.0])).tolist() == [5, 0]


def _sim_simple():
    # Serie 0: sin lanzar las 2 primeras semanas (NaN), luego demanda 0 y 5.
    # Serie 1: demanda alta que provoca rotura en la ultima semana.
    demanda = np.array([[np.nan, np.nan, 0.0, 5.0], [1.0, 1.0, 1.0, 20.0]])
    s = np.array([10.0, 3.0])
    return simular(demanda, lambda t: s, range(4), np.array([0.0, 2.0]))


def test_servicio_solo_cuenta_semanas_lanzadas_con_demanda():
    sim = _sim_simple()
    series = pd.DataFrame({"precio_medio": [1.0, 1.0], "coste_unitario": [0.6, 0.6]})
    r = kpis(sim, series)
    # Evaluables: serie 0 semana 3; serie 1 semanas 0-3 -> 5 semanas.
    assert r["semanas_evaluadas"] == 5
    perdidas = sim["unidades_perdidas"]
    esperado = np.mean([perdidas[0, 3] == 0] + [perdidas[1, i] == 0 for i in range(4)])
    assert r["servicio_ciclo"] == pytest.approx(esperado)
    assert not sim["lanzado"][0, :2].any()


def test_mantenimiento_usa_stock_medio():
    sim = _sim_simple()
    series = pd.DataFrame({"precio_medio": [1.0, 1.0], "coste_unitario": [0.6, 0.6]})
    r = kpis(sim, series)
    assert r["coste_mantenimiento"] == pytest.approx(sim["stock_medio"].sum() * 0.6 * 0.25 / 52)


def test_precio_referencia_ignora_precios_posteriores_al_corte():
    semanal = pd.DataFrame(
        {
            "sku_id": ["A", "A", "A", "B", "B"],
            "semana_inicio": pd.to_datetime(
                ["2014-01-06", "2014-05-19", "2016-01-04", "2015-01-05", "2015-01-12"]
            ),
            "precio_venta": [2.0, 2.0, 3.0, 5.0, 7.0],
        }
    )
    precio = precio_referencia(semanal, corte="2014-05-26")
    assert precio["A"] == pytest.approx(2.0)  # el 3,0 de 2016 no cuenta
    assert precio["B"] == pytest.approx(6.0)  # lanzado despues: primeras semanas


def _barrido(servicios, stocks):
    return pd.DataFrame(
        {
            "familia": "x",
            "categoria": "TODAS",
            "parametro": np.arange(len(servicios), dtype=float),
            "servicio_ciclo": servicios,
            "stock_medio_eur": stocks,
            "coste_total": stocks,
            "fill_rate": servicios,
        }
    )


def test_calibrar_elige_el_menor_parametro_que_llega():
    eleccion = calibrar(_barrido([0.90, 0.94, 0.951, 0.97], [1, 2, 3, 4]), 0.95)
    assert eleccion["x"]["parametro"] == 2.0
    assert eleccion["x"]["alcanza"]


def test_interpolar_a_servicio():
    curva = _barrido([0.946, 0.954], [150.0, 160.0])
    assert interpolar_a_servicio(curva, 0.95)["stock_medio_eur"] == pytest.approx(155.0)
