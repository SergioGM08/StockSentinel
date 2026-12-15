# StockSentinel · Python, LightGBM y Power BI

[Español](#español) · [English](#english)

<!-- Captura principal del informe (página 1 · Resumen ejecutivo): guardar en docs/img/ y quitar el comentario.
![Informe de StockSentinel](docs/img/informe_1_resumen.png)
-->

---

## Español

**Previsión de demanda semanal y política de pedido basada en cuantiles para un
comercio pequeño.** Pipeline en Python (datos, previsión, simulación de stock) e
informe en Power BI pensado para el responsable de compras.

La idea: no pedir "lo que se espera vender", sino **lo que hace falta para no
quedarse sin stock en el 95 % de las semanas**. Ese colchón sale de la
incertidumbre de la previsión de cada producto (un cuantil), no de una regla igual
para todos.

---

### Resultados clave

Datos reales de Walmart (M5): 3 tiendas, 500 productos, 1.500 series semanales.
Todas las cifras son de un año de test que los modelos no vieron al entrenar.

| | Resultado |
|---|---|
| **Stock necesario** | **22-24 % menos** que la regla simple, dando el mismo servicio (95 % de semanas sin roturas) |
| **Coste anual** (almacenaje + ventas perdidas) | **18-22 % menos** que la regla simple, al mismo servicio |
| **Precisión de la previsión** | LightGBM reduce el error un **11 %** frente a la media móvil de 4 semanas |
| **Error por producto y semana** | 30,6 % (WAPE) |
| **Error por tienda y categoría** | 6,3 % (WAPE) |

#### Qué significa para el negocio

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

#### Cómo se ha medido (sin hacer trampa)

- **Backtest con origen rodante:** 13 orígenes cada 4 semanas (mayo 2015 a mayo
  2016). En cada uno el modelo solo ve el pasado y prevé 1 a 4 semanas. Nunca se
  mezclan datos de después del origen (sin fuga de datos).
- **Políticas comparadas a igual servicio:** cada política se calibra al 95 % en un
  año de validación y se aplica tal cual en el año de test. Comparar el stock de
  dos políticas con distinto servicio no es justo: con más stock siempre se rompe menos.
- **Cuantiles comprobados:** el P95 de LightGBM cubre la demanda real en el 94-95 %
  de las semanas de test.

---

### Informe de Power BI

Cuatro páginas. Cada una empieza con un titular que dice la conclusión, y cada
tarjeta explica su cifra en lenguaje sencillo al pasar el ratón por encima.

| Página | Para qué sirve |
|---|---|
| 1 · Resumen ejecutivo | Cuánto pedir este lunes, cuántos productos se agotarán antes de que llegue el pedido, servicio a los clientes y acierto de la previsión |
| 2 · Previsión y precisión | Cuánto se equivoca la previsión, cuánto mejora a la media móvil y cómo crece el error con la antelación |
| 3 · Política de pedido y stock | Stock y coste de la política recomendada frente a la regla simple y las demás alternativas, a igual servicio |
| 4 · Detalle por SKU | Un producto en una tienda: stock, días que aguanta, cuánto pedir y previsión con su rango probable (P50 a P95). Se elige el producto con los segmentadores de la propia página (también admite *Obtener detalles* desde un visual que muestre el SKU) |

<!-- CAPTURAS: guardar en docs/img/ con estos nombres y quitar los comentarios.
![Página 1 · Resumen ejecutivo](docs/img/informe_1_resumen.png)
![Página 2 · Previsión y precisión](docs/img/informe_2_prevision.png)
![Página 3 · Política de pedido y stock](docs/img/informe_3_politica.png)
![Página 4 · Detalle por SKU](docs/img/informe_4_detalle_sku.png)
-->

*(Capturas del informe: pendientes.)*

- Qué hace cada visual y qué historia cuenta: [docs/informe_powerbi.md](docs/informe_powerbi.md).
- Modelo de datos, medidas DAX y diseño de cada página:
  [PowerBI/guia_modelo_powerbi.md](PowerBI/guia_modelo_powerbi.md).

#### Abrir el informe

El informe está guardado como proyecto de Power BI
([PowerBI/StockSentinel.pbip](PowerBI/StockSentinel.pbip)): son ficheros de texto,
así que las páginas, los visuales y las medidas se pueden leer en GitHub. El
proyecto **no lleva los datos**, así que hay que generarlos antes de abrirlo:

1. Ejecuta el pipeline (ver [Ejecución](#ejecución)) para crear `output/powerbi/*.parquet`.
2. Abre `PowerBI/StockSentinel.pbip` con Power BI Desktop.
3. En **Transformar datos → Editar parámetros**, cambia **RutaPowerBI** a la carpeta
   `output\powerbi\` de tu copia del proyecto (con la barra `\` al final). El valor
   que trae es la ruta del ordenador del autor, que no existirá en el tuyo.
4. Pulsa **Actualizar**.

---

### Cómo funciona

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

### Puesta en marcha (Windows, VS Code)

1. Comprueba qué versiones de Python tienes: `py -0`
2. Crea el entorno virtual con Python 3.12 y actívalo:
   ```powershell
   py -3.12 -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
3. En VS Code: `Ctrl+Shift+P` → *Python: Select Interpreter* → `.venv`.

### Ejecución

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

### Estructura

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
PowerBI/           # informe (proyecto .pbip) y guías del modelo y de las vistas
.claude/           # hook de ruff y skill regenerar-y-validar (Claude Code)
docs/              # metodología, decisiones y registro de cambios
```

### Documentación

- [docs/prevision.md](docs/prevision.md): datos, modelos, backtest, métricas y resultados.
- [docs/estudio_modelos.md](docs/estudio_modelos.md): estudio comparativo de los cuatro modelos de previsión, por qué gana LightGBM y ventajas e inconvenientes de cada uno.
- [docs/estudio_modelos.md](docs/estudio_modelos.md): estudio comparativo de los modelos de previsión.
- [docs/politica_pedido.md](docs/politica_pedido.md): política de pedido, simulación,
  comparación a igual servicio y preguntas típicas de entrevista.
- [docs/informe_powerbi.md](docs/informe_powerbi.md): qué hace cada visual del informe y qué historia cuenta.
- [docs/cambios.md](docs/cambios.md): registro de cambios y su impacto en las cifras.
- [PowerBI/guia_modelo_powerbi.md](PowerBI/guia_modelo_powerbi.md): modelo de Power BI, medidas,
  diseño de las páginas y cifras de control.

### Limitaciones

- Simulación semanal: no modela en qué día de la semana ocurre la rotura.
- Sin lote mínimo, espacio en lineal ni caducidad. En fresco, la merma limitaría el colchón.
- Los costes son supuestos razonables, no datos reales del comercio.

### Datos

M5 Forecasting (Walmart), publicado para la competición de Kaggle
*m5-forecasting-accuracy*. Los datos no se incluyen en este repositorio.

### Tecnologías

Python 3.12 · pandas · statsmodels · LightGBM · scikit-learn · pytest · ruff · Power BI

---

## English

**Weekly demand forecasting and a quantile-based ordering policy for a small
retailer.** A Python pipeline (data, forecasting, stock simulation) and a Power BI
report designed for the person who places the orders.

The idea: don't order "what you expect to sell", but **what you need so you don't
run out in 95 % of weeks**. That safety buffer comes from the uncertainty of each
product's forecast (a quantile), not from one rule applied to every product.

> Code, comments and detailed documentation are in Spanish.

---

### Key results

Real Walmart data (M5): 3 stores, 500 products, 1,500 weekly series.
All figures come from a test year the models never saw during training.

| | Result |
|---|---|
| **Stock needed** | **22-24 % less** than the simple rule, at the same service level (95 % of weeks without stockouts) |
| **Annual cost** (holding + lost sales) | **18-22 % less** than the simple rule, at the same service level |
| **Forecast accuracy** | LightGBM cuts the error by **11 %** against a 4-week moving average |
| **Error per product and week** | 30.6 % (WAPE) |
| **Error per store and category** | 6.3 % (WAPE) |

#### What it means for the business

1. **Less cash tied up in stock, without losing sales.** The usual rule ("4-week
   average plus an 80 % buffer") protects every product the same way. The new
   policy gives more buffer to unpredictable products and less to stable ones.
   At the same service level (96.3 % of weeks without stockouts), average stock
   falls from $157k to $119k and annual cost from $83k to $65k.
2. **A complex model only wins if the comparison is fair.** LightGBM beats the
   moving average by 11 %, but Holt-Winters **loses** to it: with only a few years
   of noisy data, estimating 52 seasonal indices mistakes noise for seasonality.
   This is reported as it is.
3. **A 30 % error per product does not mean a bad model.** A typical product sells
   about 10 units a week, and the randomness of purchases alone leaves a minimum
   error of around 15 %. When products are added up, errors cancel out: per store
   and category the error is 6.3 %. Because orders are placed per product, the
   policy covers that uncertainty with high quantiles.
4. **95 % is a business decision, not a model decision.** With a 40 % margin, the
   cost-optimal point would be a 99 % service level (19 % lower cost), but it needs
   43 % more stock. The 95 % policy frees about $51k of cash in exchange for about
   $12k more cost per year. The report shows both options side by side.

#### How it was measured (without cheating)

- **Rolling-origin backtest:** 13 origins every 4 weeks (May 2015 to May 2016).
  At each origin the model only sees the past and forecasts 1 to 4 weeks ahead.
  No data from after the origin is ever used (no data leakage).
- **Policies compared at the same service level:** each policy is calibrated to
  95 % on a validation year and applied unchanged to the test year. Comparing the
  stock of two policies with different service levels is not fair: more stock
  always means fewer stockouts.
- **Quantiles checked:** LightGBM's P95 covers real demand in 94-95 % of test weeks.

---

### Power BI report

Four pages. Each one opens with a headline that states the conclusion, and each
card explains its figure in plain words when you hover over it. The report is in Spanish.

| Page | Purpose |
|---|---|
| 1 · Executive summary (*Resumen ejecutivo*) | How much to order this Monday, how many products will run out before the order arrives, customer service and forecast accuracy |
| 2 · Forecast and accuracy (*Previsión y precisión*) | How far off the forecast is, how much it improves on the moving average and how the error grows with the horizon |
| 3 · Ordering policy and stock (*Política de pedido y stock*) | Stock and cost of the recommended policy against the simple rule and the other alternatives, at the same service level |
| 4 · SKU detail (*Detalle por SKU*) | One product in one store: stock, days it will last, how much to order and the forecast with its likely range (P50 to P95). The product is picked with the page's own slicers (*Drill through* also works from any visual that shows the SKU) |

<!-- SCREENSHOTS: save them in docs/img/ with these names and remove the comment.
![Page 1 · Executive summary](docs/img/informe_1_resumen.png)
![Page 2 · Forecast and accuracy](docs/img/informe_2_prevision.png)
![Page 3 · Ordering policy and stock](docs/img/informe_3_politica.png)
![Page 4 · SKU detail](docs/img/informe_4_detalle_sku.png)
-->

*(Report screenshots: coming soon.)*

- What each visual does and the story it tells (in Spanish): [docs/informe_powerbi.md](docs/informe_powerbi.md).
- Data model, DAX measures and page design (in Spanish):
  [PowerBI/guia_modelo_powerbi.md](PowerBI/guia_modelo_powerbi.md).

#### Opening the report

The report is saved as a Power BI project
([PowerBI/StockSentinel.pbip](PowerBI/StockSentinel.pbip)): it is made of text
files, so its pages, visuals and measures can be read on GitHub. The project
**does not include the data**, so you need to generate it before opening it:

1. Run the pipeline (see [Running it](#running-it)) to create `output/powerbi/*.parquet`.
2. Open `PowerBI/StockSentinel.pbip` in Power BI Desktop.
3. In **Transform data → Edit parameters**, set **RutaPowerBI** to the
   `output\powerbi\` folder of your copy of the project (ending with `\`). The value
   it comes with is the path on the author's computer, which will not exist on yours.
4. Click **Refresh**.

---

### How it works

```
M5 (Walmart, daily) ─► weekly sample ─► 4-model backtest ─► ordering policy ─► Parquet ─► Power BI
   src/datos/             data/procesado/    src/prevision/      src/politica/      src/exportar/
```

1. **Data** (`src/datos/`): downloads M5, picks 500 products shared by 3 stores
   (CA_1, TX_1, WI_1) using only data from before the test period, and aggregates
   to Monday-to-Sunday weeks.
2. **Forecasting** (`src/prevision/`): seasonal naive, 4-week moving average,
   Holt-Winters and LightGBM with quantile regression (P50, P80, P90, P95).
   Metrics: MAE, WAPE, bias and quantile coverage.
3. **Ordering policy** (`src/politica/`): periodic review every Monday with a
   1-week lead time. Each order brings stock up to a target level equal to a
   quantile of 2-week demand. Stockouts, stock and costs are simulated over the test year.
4. **Export** (`src/exportar/`): star schema in Parquet (`fact_ventas`,
   `fact_prevision`, `fact_simulacion_stock`, `fact_pedido` and 5 dimensions),
   checked against control figures.

Business assumptions (in `src/supuestos.py`): purchase cost = 60 % of price,
holding cost = 25 % per year, lost sale = margin.

### Setup (Windows, VS Code)

1. Check which Python versions you have: `py -0`
2. Create the virtual environment with Python 3.12 and activate it:
   ```powershell
   py -3.12 -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
3. In VS Code: `Ctrl+Shift+P` → *Python: Select Interpreter* → `.venv`.

### Running it

From the project root, in this order:

```powershell
python -m src.datos.descargar_m5          # 1. Download M5 into data/raw/m5 (~50 MB)
python -m src.datos.preparar_m5           # 2. Sample of 1,500 weekly series -> data/procesado/
python -m src.prevision.ejecutar_backtest # 3. Backtest of the 4 models -> output/prevision/ (~20 min)
python -m src.politica.ejecutar           # 4. Ordering policy and simulation -> output/politica/ (~2 min)
python -m src.politica.graficos           #    Charts in docs/img/
python -m src.exportar.ejecutar           # 5. Star schema -> output/powerbi/ (checks the figures)
```

The data and Parquet files are not in the repository: these commands generate
them. The metric CSVs and `output/powerbi/_metadata.json` are included as a
reference for the expected figures.

- Quick test with a single origin: `python -m src.prevision.ejecutar_backtest --origenes 1`
- Metrics only, without retraining: `python -m src.prevision.ejecutar_backtest --solo-metricas`
- Tests: `python -m pytest tests`
- Style: `ruff format .` and `ruff check .` (settings in `pyproject.toml`)

With Claude Code, the `regenerar-y-validar` skill runs steps 2-5, runs the tests
and compares the control figures with the previous run.

### Structure

```
data/raw/          # original M5 (not versioned)
data/procesado/    # daily and weekly sample in Parquet (not versioned)
src/datos/         # download and preparation
src/prevision/     # features, models, backtest and metrics
src/politica/      # ordering policy and simulation
src/supuestos.py   # shared business assumptions (cost, holding, lead time)
src/exportar/      # Parquet tables for Power BI
tests/             # forecasting and policy tests
output/prevision/  # backtest metrics
output/politica/   # policy comparison
output/powerbi/    # star schema for Power BI
PowerBI/           # report (.pbip project) and guides to the model and pages
.claude/           # ruff hook and regenerar-y-validar skill (Claude Code)
docs/              # methodology, decisions and change log
```

### Documentation (in Spanish)

- [docs/prevision.md](docs/prevision.md): data, models, backtest, metrics and results.
- [docs/estudio_modelos.md](docs/estudio_modelos.md#english): comparative study of the four forecasting models, why LightGBM wins and the pros and cons of each.
- [docs/estudio_modelos.md](docs/estudio_modelos.md): comparative study of the forecasting models.
- [docs/politica_pedido.md](docs/politica_pedido.md): ordering policy, simulation,
  same-service comparison and typical interview questions.
- [docs/informe_powerbi.md](docs/informe_powerbi.md): what each visual in the report does and the story it tells.
- [docs/cambios.md](docs/cambios.md): change log and its effect on the figures.
- [PowerBI/guia_modelo_powerbi.md](PowerBI/guia_modelo_powerbi.md): Power BI model, measures,
  page design and control figures.

### Limitations

- Weekly simulation: it does not model which day of the week a stockout happens.
- No minimum order size, shelf space or expiry. For fresh food, waste would limit the buffer.
- Costs are reasonable assumptions, not real data from a store.

### Data

M5 Forecasting (Walmart), released for the Kaggle competition
*m5-forecasting-accuracy*. The data is not included in this repository.

### Tech stack

Python 3.12 · pandas · statsmodels · LightGBM · scikit-learn · pytest · ruff · Power BI
