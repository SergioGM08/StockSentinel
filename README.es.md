# StockSentinel

[English](README.md) · **Español**

**Previsión de demanda semanal y política de pedido basada en cuantiles para un
comercio pequeño.** Pipeline en Python (datos, previsión, simulación de stock) e
informe en Power BI pensado para el responsable de compras.

La idea: no pedir "lo que se espera vender", sino **lo que hace falta para no
quedarse sin stock en el 95 % de las semanas**. Ese colchón sale de la
incertidumbre de la previsión de cada producto (un cuantil), no de una regla igual
para todos.

---

## Resultados clave

Datos reales de Walmart (M5): 3 tiendas, 500 productos, 1.500 series semanales.
Todas las cifras son de un año de test que los modelos no vieron al entrenar.

| | Resultado |
|---|---|
| **Stock necesario** | **22-24 % menos** que la regla simple, dando el mismo servicio (95 % de semanas sin roturas) |
| **Coste anual** (almacenaje + ventas perdidas) | **18-22 % menos** que la regla simple, al mismo servicio |
| **Precisión de la previsión** | LightGBM reduce el error un **11 %** frente a la media móvil de 4 semanas |
| **Error por producto y semana** | 30,6 % (WAPE) |
| **Error por tienda y categoría** | 6,3 % (WAPE) |

### Qué significa para el negocio

1. **Menos dinero parado sin perder ventas.** La regla habitual ("media de 4 semanas
   más un 80 % de colchón") protege igual a todos los productos. La política nueva da
   más colchón a los productos imprevisibles y menos a los estables. Con el mismo
   servicio (96,3 % de semanas sin roturas), el stock medio baja de 157 k$ a 119 k$ y
   el coste anual de 83 k$ a 65 k$.
2. **El modelo complejo solo gana si se compara bien.** LightGBM mejora a la media
   móvil un 11 %, pero Holt-Winters **pierde** contra ella: con pocos años de datos
   ruidosos, estimar 52 índices estacionales confunde ruido con estacionalidad. Se
   informa tal cual.
3. **Un 30 % de error por producto no es un mal modelo.** Un producto típico vende
   unas 10 unidades por semana, y solo la aleatoriedad de las compras ya deja un
   error mínimo de alrededor del 15 %. Al sumar productos los errores se compensan:
   por tienda y categoría el error es del 6,3 %. Como el pedido se decide por
   producto, la política cubre esa incertidumbre con cuantiles altos.
4. **El 95 % es una decisión de negocio, no del modelo.** Con un margen del 40 %, el
   óptimo contable estaría en un servicio del 99 % (coste un 19 % menor), pero exige
   un 43 % más de stock. El 95 % libera unos 51 k$ de caja a cambio de unos 12 k$ más
   de coste al año. El informe muestra las dos opciones lado a lado.

### Cómo se ha medido (sin hacer trampa)

- **Backtest con origen rodante:** 13 orígenes cada 4 semanas (mayo 2015 a mayo
  2016). En cada uno el modelo solo ve el pasado y prevé 1 a 4 semanas. Nunca se
  mezclan datos de después del origen (sin fuga de datos).
- **Políticas comparadas a igual servicio:** cada política se calibra al 95 % en un
  año de validación y se aplica tal cual en el año de test. Comparar el stock de
  dos políticas con distinto servicio no es justo: con más stock siempre se rompe menos.
- **Cuantiles comprobados:** el P95 de LightGBM cubre la demanda real en el 94-95 %
  de las semanas de test.

---

## Informe de Power BI

Cinco páginas, escritas para quien hace los pedidos y no para analistas
(la última página traduce los términos técnicos).

| Página | Para qué sirve |
|---|---|
| 1 · Esta semana | Resumen: pedido recomendado, productos urgentes, servicio y acierto |
| 2 · Qué pedir | Lista de productos por urgencia, con cuánto pedir y cuánto cuesta |
| 3 · Qué esperamos vender | Previsión de un producto con su rango probable (P50 a P95) |
| 4 · Por qué pedimos así | Stock y coste de la política recomendada frente a las alternativas |
| 5 · Fiabilidad | Acierto de cada modelo y según la antelación |

<!-- CAPTURAS: guardar en docs/img/ con estos nombres y quitar los comentarios.
![Página 1 · Esta semana](docs/img/informe_1_esta_semana.png)
![Página 2 · Qué pedir](docs/img/informe_2_que_pedir.png)
![Página 3 · Qué esperamos vender](docs/img/informe_3_prevision.png)
![Página 4 · Por qué pedimos así](docs/img/informe_4_por_que.png)
![Página 5 · Fiabilidad](docs/img/informe_5_fiabilidad.png)
-->

*(Capturas del informe: pendientes.)*

Guía del modelo de datos, medidas DAX y diseño de cada página:
[PowerBI/guia_modelo_powerbi.md](PowerBI/guia_modelo_powerbi.md).

---

## Cómo funciona

```
M5 (Walmart, diario) ─► muestra semanal ─► backtest de 4 modelos ─► política de pedido ─► Parquet ─► Power BI
   src/datos/             data/procesado/     src/prevision/          src/politica/         src/exportar/
```

1. **Datos** (`src/datos/`): descarga M5, elige 500 productos comunes a 3 tiendas
   (CA_1, TX_1, WI_1) con datos anteriores al test y agrega a semanas de lunes a domingo.
2. **Previsión** (`src/prevision/`): naive estacional, media móvil de 4 semanas,
   Holt-Winters y LightGBM con regresión cuantílica (P50, P80, P90, P95).
   Métricas: MAE, WAPE, sesgo y cobertura de cuantiles.
3. **Política de pedido** (`src/politica/`): revisión periódica cada lunes con plazo
   de 1 semana. Se pide hasta un nivel objetivo igual a un cuantil de la demanda de
   2 semanas. Se simulan roturas, stock y costes en el año de test.
4. **Exportación** (`src/exportar/`): modelo en estrella en Parquet
   (`fact_ventas`, `fact_prevision`, `fact_simulacion_stock`, `fact_pedido` y 5
   dimensiones) con validación de cifras de control.

Supuestos de negocio (en `src/supuestos.py`): coste de compra = 60 % del precio,
mantener stock = 25 % anual, venta perdida = margen.

## Puesta en marcha (Windows, VS Code)

1. Comprueba qué versiones de Python tienes: `py -0`
2. Crea el entorno virtual con Python 3.12 y actívalo:
   ```powershell
   py -3.12 -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
3. En VS Code: `Ctrl+Shift+P` → *Python: Select Interpreter* → `.venv`.

## Ejecución

Desde la raíz del proyecto, en este orden:

```powershell
python -m src.datos.descargar_m5          # 1. Descarga M5 en data/raw/m5 (~50 MB)
python -m src.datos.preparar_m5           # 2. Muestra de 1.500 series semanales -> data/procesado/
python -m src.prevision.ejecutar_backtest # 3. Backtest de los 4 modelos -> output/prevision/ (~20 min)
python -m src.politica.ejecutar           # 4. Política de pedido y simulación -> output/politica/ (~2 min)
python -m src.politica.graficos           #    Gráficos de docs/img/
python -m src.exportar.ejecutar           # 5. Modelo en estrella -> output/powerbi/ (valida las cifras)
```

Los datos y los Parquet no están en el repositorio: se generan con estos comandos.
Los CSV de métricas y `output/powerbi/_metadata.json` sí están, como referencia de
las cifras esperadas.

- Prueba rápida con un solo origen: `python -m src.prevision.ejecutar_backtest --origenes 1`
- Solo métricas, sin reentrenar: `python -m src.prevision.ejecutar_backtest --solo-metricas`
- Tests: `python -m pytest tests`
- Estilo: `ruff format .` y `ruff check .` (configuración en `pyproject.toml`)

Con Claude Code, la skill `regenerar-y-validar` hace los pasos 2-5, pasa los tests y
compara las cifras de control con la ejecución anterior.

## Estructura

```
data/raw/          # M5 original (no se versiona)
data/procesado/    # muestra diaria y semanal en Parquet (no se versiona)
src/datos/         # descarga y preparación
src/prevision/     # variables, modelos, backtest y métricas
src/politica/      # política de pedido y simulación
src/supuestos.py   # supuestos de negocio comunes (coste, mantenimiento, plazo)
src/exportar/      # tablas Parquet para Power BI
tests/             # tests de previsión y política
output/prevision/  # métricas del backtest
output/politica/   # comparación de políticas
output/powerbi/    # modelo en estrella para Power BI
PowerBI/           # informe y guía del modelo
.claude/           # hook de ruff y skill regenerar-y-validar (Claude Code)
docs/              # metodología, decisiones y registro de cambios
```

## Documentación

- [docs/prevision.md](docs/prevision.md): datos, modelos, backtest, métricas y resultados.
- [docs/politica_pedido.md](docs/politica_pedido.md): política de pedido, simulación,
  comparación a igual servicio y preguntas típicas de entrevista.
- [docs/cambios.md](docs/cambios.md): registro de cambios y su impacto en las cifras.
- [PowerBI/guia_modelo_powerbi.md](PowerBI/guia_modelo_powerbi.md): modelo de Power BI y cifras de control.

## Limitaciones

- Simulación semanal: no modela en qué día de la semana ocurre la rotura.
- Sin lote mínimo, espacio en lineal ni caducidad. En fresco, la merma limitaría el colchón.
- Los costes son supuestos razonables, no datos reales del comercio.

## Datos

M5 Forecasting (Walmart), publicado para la competición de Kaggle
*m5-forecasting-accuracy*. Los datos no se incluyen en este repositorio.

## Tecnologías

Python 3.12 · pandas · statsmodels · LightGBM · scikit-learn · pytest · ruff · Power BI
