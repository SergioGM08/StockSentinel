"""Descarga los ficheros originales de la competición M5 (Walmart).

Los CSV son los mismos que publica Kaggle en *m5-forecasting-accuracy*. Se usan
desde la copia pública de Nixtla en GitHub porque no exige cuenta de Kaggle,
lo que hace el proyecto reproducible para cualquiera que clone el repositorio.

Uso:
    python -m src.datos.descargar_m5
"""

import logging
import urllib.request
import zipfile

from src.rutas import DATA_M5

URL_M5 = "https://raw.githubusercontent.com/Nixtla/m5-forecasts/main/datasets/m5.zip"
FICHEROS_NECESARIOS = ("calendar.csv", "sell_prices.csv", "sales_train_evaluation.csv")

log = logging.getLogger(__name__)


def descargar_m5(forzar: bool = False) -> None:
    """Descarga y descomprime M5 en ``data/raw/m5``.

    Args:
        forzar: Si es True, descarga aunque los ficheros ya existan.
    """
    DATA_M5.mkdir(parents=True, exist_ok=True)
    if not forzar and all((DATA_M5 / f).exists() for f in FICHEROS_NECESARIOS):
        log.info("M5 ya está en %s; no se descarga de nuevo.", DATA_M5)
        return

    ruta_zip = DATA_M5 / "m5.zip"
    log.info("Descargando M5 (~50 MB) desde %s", URL_M5)
    urllib.request.urlretrieve(URL_M5, ruta_zip)
    with zipfile.ZipFile(ruta_zip) as z:
        # Solo se extraen los ficheros que usa el proyecto (ahorra ~250 MB).
        for nombre in FICHEROS_NECESARIOS:
            z.extract(nombre, DATA_M5)
    ruta_zip.unlink()
    log.info("Ficheros extraídos en %s", DATA_M5)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    descargar_m5()
