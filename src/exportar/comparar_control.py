"""Compara las cifras de control de dos ejecuciones de la exportacion.

Uso (desde la raiz del repositorio)::

    python -m src.exportar.comparar_control output/powerbi/_metadata_anterior.json

Lee ``output/powerbi/_metadata.json`` (ejecucion nueva) y el fichero de
referencia (ejecucion anterior) y muestra, para cada cifra de control y cada
recuento de filas, el valor anterior, el nuevo y la diferencia.

Sirve para dos cosas:
    * Tras tocar codigo que NO deberia cambiar resultados (refactor, estilo),
      todo debe salir IGUAL.
    * Tras una correccion que SI cambia resultados, la tabla dice cuanto cambia
      cada cifra, para documentarlo en ``docs/cambios.md`` y en la guia de
      Power BI.

Codigo de salida: 0 si todo es igual, 1 si algo cambia, 2 si falta un fichero.
"""

import argparse
import json
import sys
from pathlib import Path

from src.exportar import config

# Diferencia relativa por debajo de la cual dos cifras se consideran iguales
# (los KPI salen de sumas en coma flotante; LightGBM es determinista).
TOLERANCIA = 1e-6


def _aplanar(meta: dict) -> dict[str, float | str]:
    """Extrae del metadata las cifras comparables con un nombre plano.

    Args:
        meta: Contenido de ``_metadata.json``.

    Returns:
        Diccionario nombre -> valor (``control.<kpi>``, ``filas.<tabla>``...).
    """
    plano: dict[str, float | str] = {"modelo_campeon": meta.get("modelo_campeon", "")}
    plano["politica_objetivo"] = meta.get("politica_objetivo", "Servicio 95 %")
    for kpi, valor in meta.get("control_p95", {}).items():
        plano[f"control.{kpi}"] = valor
    for tabla, filas in meta.get("tablas", {}).items():
        plano[f"filas.{tabla}"] = filas
    return plano


def comparar(anterior: dict, nuevo: dict) -> list[tuple[str, object, object, str]]:
    """Compara dos metadatos cifra a cifra.

    Args:
        anterior: Metadata de referencia.
        nuevo: Metadata de la ejecucion actual.

    Returns:
        Lista de (nombre, valor anterior, valor nuevo, estado), con estado
        IGUAL, CAMBIA, NUEVO o QUITADO.
    """
    a, n = _aplanar(anterior), _aplanar(nuevo)
    filas = []
    for nombre in sorted(set(a) | set(n)):
        va, vn = a.get(nombre), n.get(nombre)
        if va is None:
            estado = "NUEVO"
        elif vn is None:
            estado = "QUITADO"
        elif isinstance(va, int | float) and isinstance(vn, int | float):
            base = max(abs(va), 1e-12)
            estado = "IGUAL" if abs(vn - va) / base <= TOLERANCIA else "CAMBIA"
        else:
            estado = "IGUAL" if va == vn else "CAMBIA"
        filas.append((nombre, va, vn, estado))
    return filas


def _formato(valor: object) -> str:
    """Formatea un valor para la tabla (porcentajes con 2 decimales)."""
    if isinstance(valor, float):
        return f"{valor:.4%}" if abs(valor) <= 1 else f"{valor:,.1f}"
    return str(valor)


def main() -> int:
    """Lee los dos metadatos, imprime la comparacion y devuelve el codigo de salida.

    Returns:
        0 si todo es igual, 1 si algo cambia, 2 si falta un fichero.
    """
    parser = argparse.ArgumentParser(description="Compara cifras de control de Power BI.")
    parser.add_argument("referencia", type=Path, help="_metadata.json de la ejecucion anterior")
    parser.add_argument("--nuevo", type=Path, default=config.DIR_SALIDA / "_metadata.json")
    args = parser.parse_args()
    for ruta in (args.referencia, args.nuevo):
        if not ruta.exists():
            print(f"No existe {ruta}", file=sys.stderr)
            return 2
    anterior = json.loads(args.referencia.read_text(encoding="utf-8"))
    nuevo = json.loads(args.nuevo.read_text(encoding="utf-8"))

    filas = comparar(anterior, nuevo)
    ancho = max(len(f[0]) for f in filas)
    print(f"{'cifra':<{ancho}}  {'anterior':>16}  {'nueva':>16}  estado")
    for nombre, va, vn, estado in filas:
        print(f"{nombre:<{ancho}}  {_formato(va):>16}  {_formato(vn):>16}  {estado}")
    cambios = [f for f in filas if f[3] != "IGUAL"]
    print(f"\n{len(cambios)} cifra(s) distinta(s) de {len(filas)}.")
    return 1 if cambios else 0


if __name__ == "__main__":
    sys.exit(main())
