"""Punto de entrada: entrena, simula, elige parametros y exporta.

Uso (desde la raiz del repositorio)::

    python -m src.politica.ejecutar

Flujo:
    1. Entrena LightGBM cuantilico dos veces: con datos hasta la validacion
       (para elegir parametros) y hasta el test (para evaluar).
    2. Simula cada politica y parametro en el ano de validacion y en el de test.
    3. Elige con la VALIDACION, para cada familia, el parametro que llega al
       servicio objetivo (95 %) y el cuantil de minimo coste; el test solo se
       mira para informar (sin fuga).
    4. Compara las familias a igual servicio (calibradas en validacion e
       interpoladas en test; ver ``comparacion.py``).
    5. Exporta Parquet para Power BI y CSV de resultados.
"""

import json
import time

import numpy as np
import pandas as pd

from src.politica import comparacion, config, politicas
from src.politica import previsores as prev
from src.politica.datos import DatosSemanales, cargar_datos
from src.politica.metricas import kpis
from src.politica.simulacion import simular

H = config.SEMANAS_PROTECCION


def indice_semana(datos: DatosSemanales, fecha: str) -> int:
    """Devuelve la posicion de un lunes en la matriz semanal."""
    return int(datos.semanas.get_loc(pd.Timestamp(fecha)))


def precalcular_s(
    datos: DatosSemanales, lunes: list[int], modelos: dict[float, object]
) -> dict[str, dict]:
    """Calcula S de todas las politicas y parametros para cada lunes.

    Precalcular evita repetir lo caro (errores historicos, predicciones) en
    cada una de las decenas de simulaciones del barrido.

    Args:
        datos: Muestra semanal.
        lunes: Indices de semana de decision.
        modelos: alfa -> modelo LightGBM a usar en esos lunes.

    Returns:
        Diccionario familia -> {(parametro, t): S}.
    """
    tabla: dict[str, dict] = {
        "regla_simple": {},
        "normal": {},
        "cuantil_residuos": {},
        "regresion_cuantilica": {},
    }
    for t in lunes:
        for c in config.COLCHONES:
            tabla["regla_simple"][(c, t)] = politicas.s_regla_simple(datos, t, c)
        for a in config.CUANTILES:
            tabla["normal"][(a, t)] = politicas.s_normal(datos, t, a)
        for a, s in politicas.s_cuantil_residuos(datos, t, config.CUANTILES).items():
            tabla["cuantil_residuos"][(a, t)] = s
        x = prev.variables(datos, t)
        for a, m in modelos.items():
            tabla["regresion_cuantilica"][(a, t)] = prev.predecir_cuantil(m, x)
    # Los cuantiles se estiman por separado y pueden cruzarse; se ordenan
    # para garantizar P50 <= P80 <= ... (regla del contrato de Power BI).
    for familia in ["cuantil_residuos", "regresion_cuantilica"]:
        for t in lunes:
            pila = np.sort(np.stack([tabla[familia][(a, t)] for a in config.CUANTILES]), axis=0)
            for i, a in enumerate(config.CUANTILES):
                tabla[familia][(a, t)] = pila[i]
    return tabla


def stock_arranque(datos: DatosSemanales, t: int) -> np.ndarray:
    """Stock inicial neutro: 2 semanas de demanda media (supuesto acordado)."""
    return np.ceil(np.nan_to_num(prev.prevision_puntual(datos, t)))


def barrido(
    datos: DatosSemanales, tabla: dict, semanas: range, periodo: str
) -> tuple[pd.DataFrame, dict]:
    """Simula todas las familias y parametros en un periodo.

    Returns:
        Tupla (KPI por familia y parametro, simulaciones guardadas).
    """
    filas, sims = [], {}
    inicio = stock_arranque(datos, semanas[0])
    cats = datos.series["categoria"]
    for familia, valores in tabla.items():
        for p in sorted({k[0] for k in valores}):
            # Se fija p y valores como argumentos por defecto: asi la funcion
            # no depende de la vuelta del bucle en que se llame.
            sim = simular(
                datos.demanda, lambda t, p=p, valores=valores: valores[(p, t)], semanas, inicio
            )
            sims[(familia, p)] = sim
            filas.append(
                {
                    "periodo": periodo,
                    "familia": familia,
                    "parametro": p,
                    "categoria": "TODAS",
                    **kpis(sim, datos.series),
                }
            )
            for c in cats.unique():
                filas.append(
                    {
                        "periodo": periodo,
                        "familia": familia,
                        "parametro": p,
                        "categoria": c,
                        **kpis(sim, datos.series, (cats == c).to_numpy()),
                    }
                )
    return pd.DataFrame(filas), sims


def cobertura(datos: DatosSemanales, tabla: dict, semanas: range, periodo: str) -> pd.DataFrame:
    """Mide si el cuantil alfa cubre de verdad el alfa % de los casos.

    Returns:
        DataFrame con la cobertura real por familia y cuantil.
    """
    filas = []
    for familia in ["normal", "cuantil_residuos", "regresion_cuantilica"]:
        for a in config.CUANTILES:
            dentro = [
                (prev.demanda_futura(datos, t) <= tabla[familia][(a, t)] + 1e-9)
                for t in semanas
                if t + H <= datos.demanda.shape[1]
            ]
            filas.append(
                {
                    "periodo": periodo,
                    "familia": familia,
                    "cuantil": a,
                    "cobertura_real": float(np.mean(dentro)),
                }
            )
    return pd.DataFrame(filas)


def main() -> None:
    """Ejecuta el flujo completo y escribe las salidas."""
    t0 = time.time()
    config.DIR_SALIDA.mkdir(parents=True, exist_ok=True)
    datos = cargar_datos()
    n = datos.demanda.shape[1]
    iv = indice_semana(datos, config.INICIO_VALIDACION)
    it = indice_semana(datos, config.INICIO_TEST)
    fin = indice_semana(datos, config.FIN_TEST)
    sem_val, sem_test = range(iv, it), range(it, fin + 1)

    # 1) Dos entrenamientos: el horizonte del ultimo lunes debe acabar antes
    #    del periodo que se va a simular.
    x_val, y_val = prev.tabla_entrenamiento(datos, 56, iv - H)
    x_tst, y_tst = prev.tabla_entrenamiento(datos, 56, it - H)
    mod_val = {a: prev.entrenar_cuantil(x_val, y_val, a) for a in config.CUANTILES}
    mod_tst = {a: prev.entrenar_cuantil(x_tst, y_tst, a) for a in config.CUANTILES}
    print(f"Modelos entrenados ({time.time() - t0:.0f} s)")

    # 2) S de cada politica en cada lunes (validacion, test y el proximo lunes).
    tabla_val = precalcular_s(datos, list(sem_val), mod_val)
    tabla_tst = precalcular_s(datos, list(sem_test) + [n], mod_tst)
    print(f"Niveles S calculados ({time.time() - t0:.0f} s)")

    res_val, _ = barrido(datos, tabla_val, sem_val, "validacion")
    res_tst, sims = barrido(datos, tabla_tst, sem_test, "test")
    resultados = pd.concat([res_val, res_tst], ignore_index=True)
    resultados.to_csv(config.DIR_SALIDA / "barrido_politicas.csv", index=False)
    calib = pd.concat(
        [
            cobertura(datos, tabla_val, sem_val, "validacion"),
            cobertura(datos, tabla_tst, sem_test, "test"),
        ]
    )
    calib.to_csv(config.DIR_SALIDA / "cobertura_cuantiles.csv", index=False)

    # 3) Parametros elegidos SOLO con validacion: cada familia, al menor
    #    parametro que llega al servicio objetivo.
    calibrado = comparacion.calibrar(res_val, config.SERVICIO_OBJETIVO)
    v_rc = res_val[(res_val.familia == "regresion_cuantilica") & (res_val.categoria != "TODAS")]
    alfa_min_coste = (
        v_rc.loc[v_rc.groupby("categoria").coste_total.idxmin()]
        .set_index("categoria")["parametro"]
        .to_dict()
    )
    eleccion = {
        "servicio_objetivo": config.SERVICIO_OBJETIVO,
        "calibrado_servicio_objetivo": calibrado,
        "colchon_regla_simple_95": calibrado["regla_simple"]["parametro"],
        "cuantil_lightgbm_95": calibrado["regresion_cuantilica"]["parametro"],
        "cuantil_minimo_coste_por_categoria": alfa_min_coste,
        "cuantil_critico_teorico": politicas.coste_critico(),
    }
    print(json.dumps(eleccion, indent=2))

    # 4) Comparacion a igual servicio (ver comparacion.py).
    tabla_comp = comparacion.comparar(res_tst, calibrado, config.SERVICIO_OBJETIVO)
    tabla_comp.to_csv(config.DIR_SALIDA / "comparacion_igual_servicio.csv", index=False)
    print(tabla_comp.round(3).to_string(index=False))

    # Politica de minimo coste: cada serie usa el cuantil de su categoria.
    cat = datos.series["categoria"].to_numpy()
    alfa_serie = np.array([alfa_min_coste[c] for c in cat])
    for t in list(sem_test) + [n]:
        tabla_tst["regresion_cuantilica"][("min_coste", t)] = np.choose(
            np.searchsorted(config.CUANTILES, alfa_serie),
            [tabla_tst["regresion_cuantilica"][(a, t)] for a in config.CUANTILES],
        )
    sims[("regresion_cuantilica", "min_coste")] = simular(
        datos.demanda,
        lambda t: tabla_tst["regresion_cuantilica"][("min_coste", t)],
        sem_test,
        stock_arranque(datos, it),
    )

    # 5) Exportar las politicas de Power BI.
    from src.politica.exportar import exportar

    exportar(datos, tabla_tst, sims, sem_test, n, eleccion, alfa_serie)
    print(f"Listo ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
