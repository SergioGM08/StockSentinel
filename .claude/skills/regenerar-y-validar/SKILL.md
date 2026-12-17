---
name: regenerar-y-validar
description: Regenera todo StockSentinel en orden (datos, backtest de previsión, política de pedido y exportación a Power BI) y comprueba las cifras de control frente al _metadata.json anterior. Usar siempre después de tocar código en src/ o supuestos.
---

# Regenerar y validar StockSentinel

Objetivo: que las tablas de `output/powerbi/` salgan del código actual y que
cualquier cambio en las cifras de control sea **intencionado y documentado**.

Ejecuta todo desde la raíz del repositorio con el Python del entorno virtual:

- Windows (Git Bash de Claude Code): `PY=.venv/Scripts/python.exe`
- Linux / Mac: `PY=.venv/bin/python`

Si `.venv` no existe, créalo antes: `python -m venv .venv` y
`$PY -m pip install -r requirements.txt`.

## Pasos (en este orden; si uno falla, para y explica el error)

1. **Guardar la referencia.** Copia las cifras de la ejecución anterior:
   ```bash
   cp output/powerbi/_metadata.json output/powerbi/_metadata_anterior.json
   ```
   Si no existe `_metadata.json`, es la primera ejecución: sáltate el paso 7.

2. **Datos** (`src/datos`).
   - Si `data/raw/m5/` tiene `calendar.csv`, `sell_prices.csv` y
     `sales_train_evaluation.csv`: `$PY -m src.datos.preparar_m5`.
   - Si no están y se ha tocado `src/datos/` o falta `data/procesado/`:
     `$PY -m src.datos.descargar_m5` (≈50 MB) y luego `preparar_m5`.
   - Si no están y no se ha tocado `src/datos/`: sáltalo y dilo
     (`data/procesado/` es determinista y ya está generado).

3. **Previsión** (backtest, ≈5-8 min):
   ```bash
   $PY -m src.prevision.ejecutar_backtest
   $PY -m src.prevision.graficos
   ```

4. **Política de pedido** (≈1-2 min):
   ```bash
   $PY -m src.politica.ejecutar
   $PY -m src.politica.graficos
   ```

5. **Exportación a Power BI**: `$PY -m src.exportar.ejecutar`
   La exportación recalcula los KPI de la política objetivo con las fórmulas
   de las medidas DAX y **falla** si no cuadran con la simulación. Todas las
   líneas `Control politica objetivo ...` deben decir `OK`.

6. **Calidad**:
   ```bash
   $PY -m pytest -q
   $PY -m ruff check .
   ```

7. **Comparar cifras de control** con la ejecución anterior:
   ```bash
   $PY -m src.exportar.comparar_control output/powerbi/_metadata_anterior.json
   ```
   - Código 0: todo igual.
   - Código 1: algo cambia. Muestra la tabla al usuario.

## Cómo interpretar el resultado

- **Cambio de código que no debía mover cifras** (refactor, estilo, docs) y
  sale algo `CAMBIA`: es un error. Investiga antes de seguir; no actualices
  documentación para "tapar" la diferencia.
- **Corrección que sí cambia cifras**: actualiza en el mismo trabajo
  1. `PowerBI/guia_modelo_powerbi.md`: tabla de la sección de política y
     las cifras de control del final (las que debe dar Power BI);
  2. `docs/politica_pedido.md` (o `docs/prevision.md`) si cambian resultados;
  3. `docs/cambios.md`: una entrada con qué se corrigió, por qué, en lenguaje
     sencillo, y una tabla antes/después de las cifras afectadas. Di si cambia
     alguna conclusión.
- Cambia el número de filas de una tabla: revisa que sea esperado (p. ej.
  más políticas o más semanas) y avisa: el modelo de Power BI puede necesitar
  ajustes.

## Al terminar

- Resume al usuario: pasos ejecutados, tiempos, tests, y la tabla de cifras
  que cambian con su explicación.
- Recuérdale actualizar el informe en Power BI Desktop (Inicio > Actualizar)
  y comprobar que la tabla de control de la guía coincide.
- Borra `output/powerbi/_metadata_anterior.json` solo si el usuario lo pide;
  no se versiona (está en `.gitignore`).
