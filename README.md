# StockSentinel · Python, LightGBM y Power BI

[Español](#español) · [English](#english)

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![LightGBM](https://img.shields.io/badge/LightGBM-cuantiles-2E8B57)
![Power BI](https://img.shields.io/badge/Power%20BI-PBIP-F2C811?logo=powerbi&logoColor=black)
![Tests](https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white)
[![Licencia: PolyForm Noncommercial](https://img.shields.io/badge/licencia-PolyForm%20Noncommercial-6E40C9)](LICENSE.md)

![Informe de StockSentinel](docs/img/informe_demo.gif)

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

![Stock medio frente a nivel de servicio de cada política](docs/img/politica_frontera.png)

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

### Los cuatro modelos de previsión

Se comparan cuatro formas de prever las ventas de la semana que viene, de la más
sencilla a la más compleja. Todas prevén con lo que se sabía el domingo del origen
(*y<sub>t</sub>* = unidades vendidas en la semana *t*; *ŷ* = previsión).

| Modelo | La idea | La matemática, en sencillo |
|---|---|---|
| **Naive estacional** | "Venderemos lo mismo que esta semana del año pasado" | *ŷ<sub>t</sub> = y<sub>t−52</sub>* |
| **Media móvil 4 semanas** | "Venderemos la media del último mes" (la regla que suele usar un comercio) | *ŷ = (y<sub>t−1</sub> + y<sub>t−2</sub> + y<sub>t−3</sub> + y<sub>t−4</sub>) / 4*, igual para las 4 semanas siguientes |
| **Holt-Winters** | Separa la serie en tres piezas que se van actualizando cada semana: nivel, tendencia y efecto de cada semana del año | *ŷ = nivel + tendencia amortiguada + estacional<sub>semana</sub>*. Cada pieza se corrige con una mezcla del dato nuevo y de su valor anterior (pesos α, β, γ). Versión aditiva, porque hay semanas con 0 ventas |
| **LightGBM (cuantiles)** | 400 árboles de decisión pequeños; cada árbol corrige el error de los anteriores (*gradient boosting*). Un único modelo aprende de las 1.500 series a la vez | Entradas: últimas semanas, misma semana del año anterior, medias de 4 a 26 semanas, variabilidad, % de semanas sin venta, precio relativo, eventos y días SNAP. Se entrena un modelo por horizonte (1 a 4 semanas) y por cuantil |

**Por qué cuantiles.** LightGBM no se entrena para acertar la media, sino con la
*pérdida pinball*: para el cuantil *q*, quedarse corto cuesta *q* y pasarse cuesta
*1 − q*. Con *q* = 0,95, quedarse corto pesa 19 veces más que pasarse, así que el
modelo aprende un valor que la demanda solo supera en el 5 % de las semanas. Ese
P95 es el que usa la política de pedido. El P50 (*q* = 0,5) es la previsión
"normal" y minimiza el error absoluto, que es lo que mide el WAPE.

**Cómo se mide el error.**
*WAPE = Σ |previsión − real| / Σ real*: qué parte de lo vendido se ha fallado.
*Sesgo = Σ (previsión − real) / Σ real*: si es negativo, el modelo se queda corto.

#### Resultados (52 semanas de test, 1.500 series, previsión P50)

| Modelo | WAPE | Acierto (1 − WAPE) | Error medio (uds/semana) | Sesgo | Frente a la media móvil |
|---|---|---|---|---|---|
| Naive estacional | 55,1 % | 44,9 % | 11,1 | +4,7 % | 60 % peor |
| Holt-Winters | 40,0 % | 60,0 % | 8,0 | +0,8 % | 16 % peor |
| Media móvil 4 semanas | 34,4 % | 65,6 % | 6,9 | −0,6 % | referencia |
| **LightGBM** | **30,6 %** | **69,4 %** | **6,2** | −3,5 % | **11 % mejor** |

![Error de cada modelo y según la antelación](docs/img/prevision_modelos.png)

**WAPE según la antelación** (semanas entre el origen y la semana prevista):

| Modelo | 1 semana | 2 semanas | 3 semanas | 4 semanas |
|---|---|---|---|---|
| Naive estacional | 55,8 % | 55,5 % | 54,2 % | 54,8 % |
| Holt-Winters | 34,6 % | 39,5 % | 41,6 % | 44,0 % |
| Media móvil 4 semanas | 31,1 % | 34,2 % | 35,4 % | 36,9 % |
| **LightGBM** | **26,5 %** | **30,0 %** | **32,2 %** | **33,7 %** |

**WAPE al sumar productos:** por tienda y categoría, LightGBM 6,3 %, media móvil
6,8 %, Holt-Winters 7,5 % y naive 12,3 %. En el total de las tres tiendas, los tres
primeros quedan casi empatados (4,2-4,4 %).

**¿Son fiables los cuantiles?** Sí: si están bien hechos, el P*q* debe cubrir la
demanda en el *q* % de las semanas. En test, P50 cubre el 52,2 %, P80 el 79,6 %,
P90 el 88,9 % y P95 el 93,9 %.

**Qué se aprende:**
- **LightGBM gana en todas las antelaciones y en las tres categorías** (FOODS 29,7 %,
  HOUSEHOLD 31,7 %, HOBBIES 35,7 %), porque ve todas las series a la vez y usa precio
  y calendario. Tiene un ligero sesgo a quedarse corto (−3,5 %), propio del P50 con
  demanda asimétrica; la política lo cubre con el P95.
- **Holt-Winters pierde contra la media móvil.** Con pocos años de ventas
  ruidosas, estimar 52 efectos semanales confunde ruido con estacionalidad, y el
  error crece rápido con la antelación.
- **El naive estacional es el peor**: lo que pasó hace un año en un producto concreto
  dice poco de la semana que viene.
- **Más complejo no siempre es mejor:** la diferencia se nota por producto, que es
  donde se decide el pedido. En el total de la tienda, los tres mejores modelos
  quedan casi empatados.

Detalle completo en [docs/prevision.md](docs/prevision.md) y estudio comparativo en [docs/estudio_modelos.md](docs/estudio_modelos.md).

---

### Informe de Power BI

Cuatro páginas pensadas para quien hace los pedidos, no para analistas. El titular
de cada página dice la conclusión (es una medida, así que cambia con los datos) y
cada tarjeta explica su cifra en lenguaje sencillo al pasar el ratón o pulsar "?".

| Página | Qué responde |
|---|---|
| **1 · Resumen ejecutivo** | Cuánto pedir este lunes (34.536 uds, $71,6 k), acierto de la previsión, fill rate y qué 23 productos se van a agotar |
| **2 · Previsión y precisión** | Error de cada modelo (WAPE), mejora frente a la media móvil, sesgo, cobertura del P90 y cómo crece el error con la antelación |
| **3 · Política de pedido y stock** | Stock, servicio y coste de cada política: la recomendada da el mismo servicio que la regla simple con $38 k menos de stock |
| **4 · Detalle por SKU** | Cualquier producto y tienda: ventas reales, previsión P50 y P95, stock, cobertura y pedido |

Desde la tabla de productos urgentes de la página 1, **clic derecho → Obtener
detalles** abre ese producto en una página de detalle oculta, y el botón Atrás
devuelve al resumen.

![Página 1 · Resumen ejecutivo](docs/img/informe_1_resumen.png)
![Página 2 · Previsión y precisión](docs/img/informe_2_prevision.png)
![Página 3 · Política de pedido y stock](docs/img/informe_3_politica.png)
![Página 4 · Detalle por SKU](docs/img/informe_4_detalle_sku.png)

**Abrir el informe.** El repositorio guarda el informe como proyecto de Power BI
(`PowerBI/StockSentinel.pbip`, en texto: JSON y TMDL), sin los datos importados.
Tras generar los Parquet (ver *Ejecución*), abre el `.pbip` en Power BI Desktop, ve a
**Transformar datos → Editar parámetros**, pon en `RutaPowerBI` la ruta de tu carpeta
`output\powerbi\` y pulsa **Actualizar**.

Modelo de datos y medidas DAX: [PowerBI/guia_modelo_powerbi.md](PowerBI/guia_modelo_powerbi.md).
Diseño y filtros de cada página: [PowerBI/guia_vistas_powerbi.html](PowerBI/guia_vistas_powerbi.html).
Qué hace cada visual y qué historia cuenta: [docs/informe_powerbi.md](docs/informe_powerbi.md).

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
python -m src.prevision.graficos          #    Gráfico de modelos de docs/img/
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

Para comparar las cifras de control con las de una ejecución anterior, guarda antes
una copia de `output/powerbi/_metadata.json` y pásala como argumento a
`python -m src.exportar.comparar_control`.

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
PowerBI/           # informe (.pbip) y guías del modelo y de las páginas
.claude/           # hook de ruff (Claude Code)
docs/              # metodología, decisiones y registro de cambios
```

### Documentación

- [docs/prevision.md](docs/prevision.md): datos, modelos, backtest, métricas y resultados.
- [docs/estudio_modelos.md](docs/estudio_modelos.md): estudio comparativo de los cuatro modelos de previsión, por qué gana LightGBM y ventajas e inconvenientes de cada uno.
- [docs/informe_powerbi.md](docs/informe_powerbi.md): qué hace cada visual del informe y qué historia cuenta.
- [docs/politica_pedido.md](docs/politica_pedido.md): política de pedido, simulación,
  comparación a igual servicio y preguntas típicas de entrevista.
- [docs/cambios.md](docs/cambios.md): registro de cambios y su impacto en las cifras.
- [PowerBI/guia_modelo_powerbi.md](PowerBI/guia_modelo_powerbi.md): modelo de Power BI y cifras de control.

### Limitaciones

- Simulación semanal: no modela en qué día de la semana ocurre la rotura.
- Sin lote mínimo, espacio en lineal ni caducidad. En fresco, la merma limitaría el colchón.
- Los costes son supuestos razonables, no datos reales del comercio.

### Datos

M5 Forecasting (Walmart), publicado para la competición de Kaggle
*m5-forecasting-accuracy*. Los datos no se incluyen en este repositorio.

**Mismos datos, evaluación propia.** El backtest, la muestra y las métricas son de
este proyecto. Las cifras no se pueden comparar con el ranking de Kaggle: la
competición prevé ventas diarias de las 30.490 series y usa otra métrica (WRMSSE),
mientras que aquí se prevén semanas de 1.500 series y se mide con WAPE.

### Tecnologías

Python 3.12 · pandas · statsmodels · LightGBM · scikit-learn · pytest · ruff · Power BI

### Licencia

Código disponible bajo la licencia [PolyForm Noncommercial 1.0.0](LICENSE.md): puedes
verlo, probarlo y modificarlo para fines no comerciales (estudio, investigación,
proyectos personales).

**El uso comercial necesita una licencia aparte**, también si es para uso interno de
una empresa o para dar servicio a un cliente. Si te interesa, contacta conmigo a
través de mi [perfil de GitHub](https://github.com/SergioGM08).

La licencia cubre el código, el informe y la documentación de este proyecto. Los datos
M5 y las librerías de terceros conservan sus propias condiciones.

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

![Average stock against service level for each policy](docs/img/politica_frontera.png)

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

### The four forecasting models

Four ways of forecasting next week's sales are compared, from the simplest to the
most complex. All of them only use what was known on the origin Sunday
(*y<sub>t</sub>* = units sold in week *t*; *ŷ* = forecast).

| Model | The idea | The maths, simply put |
|---|---|---|
| **Seasonal naive** | "We'll sell the same as this week last year" | *ŷ<sub>t</sub> = y<sub>t−52</sub>* |
| **4-week moving average** | "We'll sell last month's average" (the rule a small shop usually follows) | *ŷ = (y<sub>t−1</sub> + y<sub>t−2</sub> + y<sub>t−3</sub> + y<sub>t−4</sub>) / 4*, the same for the next 4 weeks |
| **Holt-Winters** | Splits the series into three parts that are updated every week: level, trend and the effect of each week of the year | *ŷ = level + damped trend + seasonal<sub>week</sub>*. Each part is corrected with a blend of the new data point and its previous value (weights α, β, γ). Additive version, because some weeks have 0 sales |
| **LightGBM (quantiles)** | 400 small decision trees; each tree corrects the error of the previous ones (gradient boosting). A single model learns from all 1,500 series at once | Inputs: recent weeks, same week last year, 4- to 26-week averages, variability, % of weeks with no sales, relative price, events and SNAP days. One model per horizon (1 to 4 weeks) and per quantile |

**Why quantiles.** LightGBM is not trained to hit the average but with the
*pinball loss*: for quantile *q*, falling short costs *q* and overshooting costs
*1 − q*. With *q* = 0.95, falling short weighs 19 times more than overshooting, so
the model learns a value that demand only exceeds in 5 % of weeks. That P95 is what
the ordering policy uses. The P50 (*q* = 0.5) is the "normal" forecast and minimises
absolute error, which is what WAPE measures.

**How error is measured.**
*WAPE = Σ |forecast − actual| / Σ actual*: the share of sales that was missed.
*Bias = Σ (forecast − actual) / Σ actual*: negative means the model falls short.

#### Results (52 test weeks, 1,500 series, P50 forecast)

| Model | WAPE | Accuracy (1 − WAPE) | Mean error (units/week) | Bias | Against the moving average |
|---|---|---|---|---|---|
| Seasonal naive | 55.1 % | 44.9 % | 11.1 | +4.7 % | 60 % worse |
| Holt-Winters | 40.0 % | 60.0 % | 8.0 | +0.8 % | 16 % worse |
| 4-week moving average | 34.4 % | 65.6 % | 6.9 | −0.6 % | baseline |
| **LightGBM** | **30.6 %** | **69.4 %** | **6.2** | −3.5 % | **11 % better** |

![Error of each model and by horizon](docs/img/prevision_modelos.png)

**WAPE by horizon** (weeks between the origin and the forecast week):

| Model | 1 week | 2 weeks | 3 weeks | 4 weeks |
|---|---|---|---|---|
| Seasonal naive | 55.8 % | 55.5 % | 54.2 % | 54.8 % |
| Holt-Winters | 34.6 % | 39.5 % | 41.6 % | 44.0 % |
| 4-week moving average | 31.1 % | 34.2 % | 35.4 % | 36.9 % |
| **LightGBM** | **26.5 %** | **30.0 %** | **32.2 %** | **33.7 %** |

**WAPE when products are added up:** per store and category, LightGBM 6.3 %,
moving average 6.8 %, Holt-Winters 7.5 % and naive 12.3 %. For the three stores
combined, the top three are almost tied (4.2-4.4 %).

**Are the quantiles reliable?** Yes: if they are well built, P*q* should cover
demand in *q* % of weeks. In the test year, P50 covers 52.2 %, P80 79.6 %, P90
88.9 % and P95 93.9 %.

**Takeaways:**
- **LightGBM wins at every horizon and in all three categories** (FOODS 29.7 %,
  HOUSEHOLD 31.7 %, HOBBIES 35.7 %), because it sees every series at once and uses
  price and calendar. It slightly under-forecasts (−3.5 %), which is typical of a
  P50 with skewed demand; the policy covers it with the P95.
- **Holt-Winters loses to the moving average.** With only a few years of noisy
  sales, estimating 52 weekly effects mistakes noise for seasonality, and its error
  grows quickly with the horizon.
- **Seasonal naive is the worst**: what one product sold a year ago says little
  about next week.
- **More complex is not always better:** the gap shows per product, which is where
  orders are decided. For a whole store, the top three models are almost tied.

Full details (in Spanish) in [docs/prevision.md](docs/prevision.md); comparative study, in English too, in [docs/estudio_modelos.md](docs/estudio_modelos.md#english).

---

### Power BI report

Four pages designed for the person placing orders rather than for analysts. Each
page title states the conclusion (it is a measure, so it updates with the data) and
each card explains its figure in plain words on hover or via the "?" icon. The
report is in Spanish.

| Page | What it answers |
|---|---|
| **1 · Executive summary** | How much to order this Monday (34,536 units, $71.6k), forecast accuracy, fill rate and which 23 products are about to run out |
| **2 · Forecast and accuracy** | Error of each model (WAPE), improvement over the moving average, bias, P90 coverage and how error grows with the horizon |
| **3 · Ordering policy and stock** | Stock, service and cost of each policy: the recommended one gives the same service as the simple rule with $38k less stock |
| **4 · SKU detail** | Any product and store: actual sales, P50 and P95 forecast, stock, coverage and order |

From the urgent products table on page 1, **right-click → Drill through** opens
that product on a hidden detail page, and the Back button returns to the summary.

![Page 1 · Executive summary](docs/img/informe_1_resumen.png)
![Page 2 · Forecast and accuracy](docs/img/informe_2_prevision.png)
![Page 3 · Ordering policy and stock](docs/img/informe_3_politica.png)
![Page 4 · SKU detail](docs/img/informe_4_detalle_sku.png)

**Opening the report.** The repository stores the report as a Power BI project
(`PowerBI/StockSentinel.pbip`, plain text: JSON and TMDL) without the imported data.
After generating the Parquet files (see *Running it*), open the `.pbip` in Power BI
Desktop, go to **Transform data → Edit parameters**, set `RutaPowerBI` to your
`output\powerbi\` folder and click **Refresh**.

Data model and DAX measures (in Spanish): [PowerBI/guia_modelo_powerbi.md](PowerBI/guia_modelo_powerbi.md).
Page design and filters (in Spanish): [PowerBI/guia_vistas_powerbi.html](PowerBI/guia_vistas_powerbi.html).
What each visual does and the story it tells: [docs/informe_powerbi.md](docs/informe_powerbi.md#english).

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
python -m src.prevision.graficos          #    Model chart in docs/img/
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

To compare the control figures with a previous run, first save a copy of
`output/powerbi/_metadata.json` and pass it as an argument to
`python -m src.exportar.comparar_control`.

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
PowerBI/           # report (.pbip) and model and page guides
.claude/           # ruff hook (Claude Code)
docs/              # methodology, decisions and change log
```

### Documentation (in Spanish)

- [docs/prevision.md](docs/prevision.md): data, models, backtest, metrics and results.
- [docs/estudio_modelos.md](docs/estudio_modelos.md#english): comparative study of the four forecasting models, why LightGBM wins and the pros and cons of each (English version included).
- [docs/informe_powerbi.md](docs/informe_powerbi.md#english): what each visual in the report does and the story it tells (English version included).
- [docs/politica_pedido.md](docs/politica_pedido.md): ordering policy, simulation,
  same-service comparison and typical interview questions.
- [docs/cambios.md](docs/cambios.md): change log and its effect on the figures.
- [PowerBI/guia_modelo_powerbi.md](PowerBI/guia_modelo_powerbi.md): Power BI model and control figures.

### Limitations

- Weekly simulation: it does not model which day of the week a stockout happens.
- No minimum order size, shelf space or expiry. For fresh food, waste would limit the buffer.
- Costs are reasonable assumptions, not real data from a store.

### Data

M5 Forecasting (Walmart), released for the Kaggle competition
*m5-forecasting-accuracy*. The data is not included in this repository.

**Same data, own evaluation.** The backtest, sample and metrics were built for this
project. The figures cannot be compared with the Kaggle leaderboard: the
competition forecasts daily sales for all 30,490 series and uses another metric
(WRMSSE), while this project forecasts weeks for 1,500 series and measures WAPE.

### Tech stack

Python 3.12 · pandas · statsmodels · LightGBM · scikit-learn · pytest · ruff · Power BI

### License

Source available under the [PolyForm Noncommercial License 1.0.0](LICENSE.md): you can
read, try and modify it for noncommercial purposes (study, research, personal
projects).

**Commercial use requires a separate license**, including internal use within a
company or providing a service to a client. If you are interested, contact me through
my [GitHub profile](https://github.com/SergioGM08).

The license covers this project's code, report and documentation. The M5 data and
third-party libraries keep their own terms.
