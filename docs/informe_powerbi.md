# StockSentinel · El informe de Power BI, página a página

[Español](#español) · [English](#english)

---

## Español

Este documento explica qué enseña cada página y cada visual del informe
`PowerBI/StockSentinel.pbip`, cómo se lee y qué decisión ayuda a tomar. Está
escrito a partir de la definición real del proyecto (`StockSentinel.Report/definition`
y las medidas de `StockSentinel.SemanticModel/definition/tables/_Medidas.tmdl`). Las
cifras son las del último pedido (lunes 23/05/2016) y del año de test
(25/05/2015 → 16/05/2016), y salen de `output/powerbi/`, `output/prevision/` y
`output/politica/`.

---

### 1. Para quién es y qué historia cuenta

El informe está pensado para el **responsable de compras** de un comercio pequeño,
no para un analista. Por eso cada página abre con una frase que da la conclusión
(un título dinámico calculado con una medida) y usa palabras de negocio: "pedido
recomendado", "productos urgentes", "acierto de la previsión".

Tiene cuatro páginas visibles y una oculta, que responden a estas preguntas:

1. **Resumen ejecutivo**: ¿cuánto pido este lunes y qué es urgente?
2. **Previsión y precisión**: ¿por qué me puedo fiar de la previsión?
3. **Política de pedido y stock**: ¿por qué pedir así y no con la regla de siempre?
4. **Detalle SKU**: ¿qué pasa con este producto (o estos productos) en esta tienda?
5. **Detalle por SKU urgentes** (oculta): la ficha de un producto urgente, a la que
   solo se llega desde la página 1.

**Recorrido recomendado.** Empezar por la página 1 para la decisión de la semana y,
desde su tabla de productos urgentes, abrir los que preocupen; si surge la duda "¿y
esto es fiable?", pasar a la 2; si la duda es "¿no estamos guardando demasiado
stock?", a la 3; y usar la 4 para revisar cualquier otro producto.

**Cómo se navega.**

- **Segmentadores** (listas desplegables arriba a la derecha): tienda y categoría en
  la página 1; tienda, categoría y patrón de demanda en la 2; tienda y SKU en la 4.
  El de **tienda** está sincronizado entre las páginas 1, 2 y 4: al elegir una tienda
  en una, las otras la mantienen. La página 3 no tiene segmentadores: muestra siempre
  las 3 tiendas y los 500 productos, porque compara políticas sobre el conjunto
  completo.
- **Obtener detalles (drill-through).** En la tabla "Productos a punto de agotarse"
  de la página 1, **clic derecho en un producto → Obtener detalles** abre la página
  oculta "Detalle por SKU urgentes" filtrada por ese SKU y esa tienda (los dos campos
  de obtener detalles son `dim_producto[sku_id]` y `dim_tienda[tienda_id]`). El botón
  **Atrás** (arriba a la izquierda) devuelve al resumen. Esa página no está
  sincronizada con los segmentadores del resto, para que la elección de la página 1
  no se pierda.
- **Tooltips de ayuda.** Al pasar el ratón sobre cualquier tarjeta aparece una
  explicación en lenguaje sencillo con la cifra actual ("Ahora: …"). Son medidas de
  texto de la carpeta *6 Ayuda* (por ejemplo `Ayuda Fill rate`), así que se
  actualizan con los filtros.

---

### 2. Página a página

#### Página 1 · Resumen ejecutivo

**Objetivo:** en diez segundos, saber cuánto pedir este lunes, cuántos productos
corren peligro y si la previsión es fiable. **Pregunta de negocio:** ¿cuánto pido y
por dónde empiezo?

**Filtros de página:** `dim_politica[tipo] = servicio_calibrado` (la política
recomendada, "Servicio 95 %") y `dim_modelo[es_campeon] = True` (LightGBM). Van a
nivel de página porque aquí no se comparan políticas ni modelos: todo lo que se ve
es lo que de verdad se usaría.

| Visual | Qué muestra | Cómo leerlo y conclusión |
|---|---|---|
| Título (tarjeta) | Medida `Título Esta semana` | "Este lunes toca pedir 34.536 unidades por $71,6 k". Es la decisión de la semana en una frase. |
| Tarjeta **Pedido recomendado ($)** | Suma de `importe_pedido` (a precio de compra) en la última fecha de pedido | **$71,6 k**. El tooltip añade las unidades (34.536). Es el dinero que hay que comprometer este lunes. |
| Tarjeta **Acierto de la previsión** | 1 − WAPE del modelo campeón | **69,4 %** (WAPE 30,6 %). Es una forma positiva de decir el error; la página 2 lo explica. |
| Tarjeta **Fill rate** | Unidades servidas / demanda en la simulación del año de test | **98,3 %**: de cada 100 unidades que pidieron los clientes, se sirvieron unas 98. Confirma que la política no deja clientes sin atender. |
| Tarjeta **Productos urgentes (tienda-SKU)** | Medida `Productos urgentes`: combinaciones tienda-producto cuyo stock dura menos de 7 días con la venta prevista | **23**. Son las que se agotarán antes de que llegue el pedido (plazo de 1 semana): hay que pedirlas primero. Se reparten 8 en CA_1, 8 en TX_1 y 7 en WI_1 (calculado de `output/powerbi/fact_pedido.parquet`). Se cuenta por tienda-SKU porque el mismo producto puede ir bien en una tienda y mal en otra. |
| Líneas **Ventas reales vs. previstas (unidades por semana)** | Eje `semana_inicio`; `Real backtest` ("Ventas reales"), `Previsión (pasado)` y `Previsión (futuro)` (las dos son el P50, partido en la última semana con ventas reales, 16/05/2016) | Filtro de visual: `semana_inicio` posterior o igual al **01/02/2016**. Muestra las últimas 16 semanas con ventas reales y la previsión de las 4 siguientes (23/05 a 13/06/2016) como continuación. Si en el pasado las dos líneas van juntas, es razonable fiarse del tramo futuro. Se usa una fecha fija porque un filtro de "fecha relativa" cuenta desde hoy y, como los datos acaban en mayo de 2016, dejaría el gráfico vacío. |
| Columnas **Cuánto comprar por categoría** | Eje `categoria`; medida `Pedido recomendado ($)`, de mayor a menor | FOODS $42,3 k, HOUSEHOLD $19,7 k, HOBBIES $9,5 k. Dice dónde se va el dinero del pedido: casi 6 de cada 10 dólares son alimentación. |
| Tabla **Productos a punto de agotarse (uds)** | Tienda, SKU, `Días de cobertura`, stock y pedido (uds); filtro de visual `Estado = Urgente`; ordenada por días de cobertura, de menor a mayor | Las 23 combinaciones urgentes, empezando por la que antes se queda sin stock. Es la lista de trabajo del lunes. El subtítulo recuerda el gesto: clic derecho → Obtener detalles para ver la ficha del producto. |

#### Página 2 · Previsión y precisión

**Objetivo:** demostrar que la previsión de LightGBM es mejor que los métodos
sencillos y que su rango de incertidumbre está bien hecho. **Pregunta de negocio:**
¿por qué me fío de la previsión?

**Sin filtro de página de modelo**, a propósito: el gráfico de barras necesita los
cuatro modelos. Por eso el filtro del campeón va **en cada visual** que lo necesita.

| Visual | Qué muestra | Cómo leerlo y conclusión |
|---|---|---|
| Título | `Título Fiabilidad` | "La previsión acierta 7 de 10 unidades y mejora a los métodos sencillos". |
| Tarjeta **WAPE** (filtro de visual `es_campeon = True`) | Σ\|real − P50\| / Σ real, solo backtest | **30,6 %**: de cada 100 unidades vendidas, la previsión semanal por producto y tienda se desvía unas 31. Es el error más exigente, producto a producto. |
| Tarjeta **Mejora vs media móvil** (mismo filtro) | (WAPE media móvil − WAPE) / WAPE media móvil | **+11,1 %**: LightGBM se equivoca un 11 % menos que "la media de las últimas 4 semanas", la regla sencilla más difícil de batir. |
| Tarjeta **Sesgo** (mismo filtro) | Σ(P50 − real) / Σ real | **−3,5 %**: la previsión central se queda un poco corta. No es grave porque el pedido no se basa en el P50 sino en el P95, que añade colchón. |
| Tarjeta **Cobertura P90** (mismo filtro) | % de semanas en que lo vendido quedó por debajo del P90 | **88,9 %**, muy cerca del 90 % ideal: el rango "alto" de la previsión es honesto, y eso es lo que permite usarlo para pedir. |
| Barras **WAPE por modelo** | Eje `dim_modelo[Nombre modelo]`; medida `WAPE`; de mayor a menor | Naive estacional 55,1 %, Holt-Winters 40,0 %, Media móvil 4 sem. 34,4 %, LightGBM 30,6 % (`output/prevision/metricas_global.csv`). La columna calculada `Nombre modelo` pone nombres legibles en el eje en lugar de los internos (`media_movil_4`). Repetir el año pasado es el peor método; el modelo elegido es el mejor de los cuatro. |
| Líneas **WAPE por horizonte semanal** | Eje `horizonte_semanas` (1 a 4); medida `WAPE`; filtro de visual `es_campeon = True` | Solo el campeón: **26,5 % a 1 semana**, 30,0 % a 2, 32,1 % a 3 y **33,7 % a 4 semanas** (`output/prevision/metricas_por_horizonte.csv`). Cuanto más lejos, más error; por eso el pedido se revisa cada lunes con la previsión más reciente. |

El segmentador de **patrón de demanda** (suave, intermitente, errática) sirve para
ver que los productos de venta irregular se prevén peor.

#### Página 3 · Política de pedido y stock

**Objetivo:** justificar la forma de pedir. **Pregunta de negocio:** ¿por qué esta
política y no la regla de siempre ni otra?

Aquí se comparan las **6 políticas** de `dim_politica` (P50, P80, P90, Servicio 95 %,
Mínimo coste y Regla simple +80 %), simuladas sobre las 52 semanas de test. Por eso
**no hay filtro de página de política**; las tarjetas que hablan de la política
recomendada llevan su propio filtro y lo dicen en el nombre: "(política calibrada)".

| Visual | Qué muestra | Cómo leerlo y conclusión |
|---|---|---|
| Título | `Título Por qué` | "Con el método recomendado tenemos el mismo servicio con $38 k menos de stock". |
| Tarjeta **Ahorro de stock vs método anterior ($)** | Stock medio de la regla simple − stock medio de "Servicio 95 %" (la medida fija las dos políticas, no necesita filtro) | **$38,0 k** (157,2 k$ − 119,2 k$): un 24 % menos de dinero parado en el almacén cada semana. |
| Tarjeta **Ahorro vs regla simple ($) (política calibrada)** | Coste total de la regla simple − coste total de la política filtrada; filtro de visual `tipo = servicio_calibrado` | **$18,5 k** al año (83,2 k$ − 64,7 k$), un 22 % menos. Sin el filtro, la tarjeta mezclaría las 6 políticas y daría una cifra sin sentido. |
| Tarjeta **Nivel de servicio de ciclo (política calibrada)** | % de semanas con demanda sin ninguna unidad perdida; mismo filtro | **96,3 %**, igual que la regla simple (96,3 %). Es la prueba de que el ahorro no se paga con más roturas. |
| Dispersión **Inversión en stock vs. nivel de servicio** | Detalle `etiqueta`; X `Stock medio ($)`; Y `Nivel de servicio de ciclo`; tamaño `Coste total política ($)`; línea de referencia en 95 % (subtítulo "Mínimo de 95 % de servicio"); burbujas verdes si llegan al 95 % y grises si no (medida `Color stock vs servicio`) | Cada burbuja es una política. Cuanto más arriba y más a la izquierda, mejor. "Servicio 95 %" (96,3 %, 119,2 k$) y la regla simple (96,3 %, 157,2 k$) están a la misma altura, pero la regla simple está mucho más a la derecha. P50, P80 y P90 quedan en gris, por debajo del 95 %; "Mínimo coste" llega al 99,1 % a cambio de 170,7 k$ de stock. |
| Barras apiladas **Desglose del coste: almacenaje vs. ventas perdidas** | Eje `etiqueta`; `Coste de mantenimiento ($)` + `Margen perdido ($)` | P50 tiene poco stock (13,6 k$) pero pierde 311,2 k$ de margen; "Mínimo coste" casi no pierde ventas (9,6 k$) pero paga 42,7 k$ de almacén. "Servicio 95 %" equilibra los dos (29,8 k$ + 34,9 k$). |
| Matriz por política | Filas `etiqueta` ("Política"); servicio de ciclo, fill rate, stock medio, coste total, sobrecoste vs mínimo coste, ahorro vs regla simple; ordenada por ahorro | La tabla de referencia con todas las cifras. **Sin fila de total**, porque sumar seis alternativas excluyentes no significa nada. "Mínimo coste" es la más barata (+31,0 k$ de ahorro) pero inmoviliza mucho más stock; "Servicio 95 %" cuesta 12,4 k$ más que el mínimo y cumple el objetivo con el menor stock. |

#### Página 4 · Detalle SKU

**Objetivo:** revisar cualquier producto, o un grupo de productos, en una tienda.
**Pregunta de negocio:** ¿cuánto queda, cuánto pido y cuánto espero vender?

Es una página normal, **sin obtener detalles**: se filtra con sus segmentadores
**Tienda** (sincronizado con las páginas 1 y 2) y **SKU**. **Filtros de página:**
`tipo = servicio_calibrado` y `es_campeon = True`, como en la página 1.

| Visual | Qué muestra | Cómo leerlo y conclusión |
|---|---|---|
| Título | `Título Producto` | Se adapta a lo elegido: "<SKU> en <tienda>: …" con un producto, "N productos en <tienda>: …" con varios y "Todos los productos en todas las tiendas: esperamos vender unas 31.547 unidades por semana" sin filtro (media del P50 de las 4 semanas futuras). |
| Tarjeta **Stock disponible (uds)** | Stock en la fecha del último pedido | Total sin filtrar: **64.376 uds**. Con un producto, lo que hay ahora en el almacén. |
| Tarjeta **Días de cobertura** | Stock disponible / venta diaria prevista (P50) | Cuántos días aguanta el stock. Menos de 7 = se agota antes de que llegue el pedido. |
| Tarjeta **Pedido recomendado (uds)** | Cantidad recomendada el último lunes | Total: **34.536 uds**; con un producto, lo que hay que pedir de él. |
| Tarjeta **Estado** | Semáforo: Urgente (< 7 días), Pronto (7 a 14), Bien (≥ 14) | La decisión resumida para lo elegido. |
| Líneas **Real backtest, Previsión P50 y Previsión P95 (un SKU)** | Eje `semana_inicio`; `Real backtest` ("Ventas reales"), `Previsión P50` y **`Previsión P95 (un SKU)`** | Todo el periodo de previsión (25/05/2015 → 13/06/2016). La línea P95 es "para ir seguros", la cantidad que cubre 95 de cada 100 semanas. **Solo aparece con un único producto**: la medida usa `HASONEVALUE(sku_id)` porque sumar el P95 de varios productos no da el P95 del total (sale muy exagerado: unos 50 k frente a unos 31 k del P50, ya que no todos los productos tienen su semana alta a la vez). |
| Tabla **próximas 4 semanas** | `Semana`, `Previsión P50`, `Previsión P95` titulada **"P95 suma SKU"**; filtro de visual `fact_prevision[tipo] = futuro` | Con un producto, la previsión semana a semana. Con varios o ninguno muestra el total (P50 de 30.374 a 32.209 uds por semana) y la suma de los P95 (48.461 a 53.586); el título "suma SKU" avisa de que esa suma no es un P95 real del total. |
| Tabla de ficha del producto | `Precio medio`, `Categoría`, `Clase` (ABC), `Patrón` | Contexto: si es un producto importante (clase A) y si su venta es regular o errática (y, por tanto, más difícil de prever). |

#### Página oculta · Detalle por SKU urgentes

**Objetivo:** ver la ficha de un producto urgente sin salir del flujo del lunes.
Está oculta en la barra de páginas y **solo se llega con clic derecho → Obtener
detalles** desde la tabla "Productos a punto de agotarse" de la página 1. Recibe el
SKU y la tienda de la fila elegida, mantiene los filtros de política y modelo de la
página 4 y tiene el botón **Atrás** para volver al resumen. Sus visuales son los
mismos que los de la página 4 (título, cuatro tarjetas, líneas con P95, tabla de las
próximas 4 semanas y ficha), así que siempre muestra un solo producto en una sola
tienda: la línea P95 aparece y el estado sale "Urgente".

---

### 3. Decisiones de diseño

- **Dos páginas de detalle.** La oculta sirve al flujo "veo un urgente → lo abro →
  vuelvo", y la visible permite explorar cualquier producto sin pasar por el
  resumen. Separarlas evita que la página de obtener detalles quede filtrada por una
  elección antigua cuando se entra desde el menú.
- **Filtros de visual en lugar de filtros de página cuando la página compara.** En
  la página 2 las barras necesitan los 4 modelos, y en la 3 la dispersión, las barras
  y la matriz necesitan las 6 políticas. Un filtro de página los dejaría en uno solo.
  Por eso el campeón o la política calibrada se fijan solo en las tarjetas, y el
  nombre de la tarjeta lo dice ("(política calibrada)") para que se entienda sin
  abrir el panel de filtros.
- **Comparar políticas a igual servicio.** Pedir más siempre da más servicio, así que
  comparar costes sin igualar el servicio es engañoso. La regla simple y la política
  recomendada se calibraron para llegar al 95 % en validación y luego se midieron en
  test (las dos dan 96,3 %). Interpolando ambas curvas al 95 % exacto
  (`output/politica/comparacion_igual_servicio.csv`) el ahorro es del 22 % en stock y
  del 18 % en coste; sin interpolar, del 24 % y el 22 %.
- **Vocabulario de negocio.** Títulos que dan la conclusión, nombres legibles de
  modelos y tooltips en lenguaje sencillo, porque quien decide el pedido no tiene por
  qué saber qué es un WAPE o un cuantil.
- **El P95 no se suma.** De ahí la medida `Previsión P95 (un SKU)` en el gráfico y el
  título "P95 suma SKU" en la tabla.
- **Medidas explícitas.** El modelo no permite sumar columnas sin una medida, para no
  sumar por error precios o cuantiles.

### 4. Limitaciones conocidas

- **Sin producto elegido, las tarjetas de la página 4 agregan todo**: los días de
  cobertura salen 14,3 (calculado de `fact_pedido.parquet`) y el estado "Bien",
  aunque haya 23 combinaciones urgentes. Esas tarjetas tienen sentido con un producto
  y una tienda; para los urgentes está la tabla de la página 1.
- **El "hoy" es fijo**: el último pedido es el del 23/05/2016, porque los datos M5
  terminan el 22/05/2016. El filtro de fecha de la página 1 es una fecha fija por la
  misma razón.
- **Las cifras de servicio y coste son de una simulación** del año de test con
  supuestos propios (coste 60 % del precio, mantener stock 25 % anual, plazo de una
  semana), no de un almacén real.
- **La página 3 no se puede filtrar** por tienda ni categoría.

---

## English

This document explains what each page and each visual of the
`PowerBI/StockSentinel.pbip` report shows, how to read it and which decision it
supports. It is written from the real project definition (`StockSentinel.Report/definition`
and the measures in `StockSentinel.SemanticModel/definition/tables/_Medidas.tmdl`).
Figures are from the latest order (Monday 23/05/2016) and from the test year
(25/05/2015 → 16/05/2016), taken from `output/powerbi/`, `output/prevision/` and
`output/politica/`. Report labels are in Spanish; English translations are given in
brackets.

---

### 1. Who it is for and the story it tells

The report is designed for the **purchasing manager** of a small retailer, not for an
analyst. Each page opens with a sentence that states the conclusion (a dynamic title
computed by a measure) and uses business language: "recommended order", "urgent
products", "forecast accuracy".

It has four visible pages and one hidden page, answering these questions:

1. **Resumen ejecutivo** (Executive summary): how much do I order this Monday, and
   what is urgent?
2. **Previsión y precisión** (Forecast and accuracy): why can I trust the forecast?
3. **Política de pedido y stock** (Ordering policy and stock): why order this way and
   not with the usual rule?
4. **Detalle SKU** (SKU detail): what is happening with this product (or these
   products) in this store?
5. **Detalle por SKU urgentes** (Urgent SKU detail, hidden): the sheet of one urgent
   product, reachable only from page 1.

**Suggested path.** Start on page 1 for this week's decision and, from its urgent
products table, open the ones that worry you; if the question is "is this
reliable?", go to page 2; if it is "aren't we holding too much stock?", go to page 3;
use page 4 to check any other product.

**Navigation.**

- **Slicers** (drop-down lists at the top right): store and category on page 1;
  store, category and demand pattern on page 2; store and SKU on page 4. The
  **store** slicer is synced across pages 1, 2 and 4: picking a store on one keeps it
  on the others. Page 3 has no slicers: it always shows the 3 stores and 500
  products, because it compares policies on the full set.
- **Drill-through.** In the "Productos a punto de agotarse" (products about to run
  out) table on page 1, **right-click a product → Drill through** opens the hidden
  page "Detalle por SKU urgentes" filtered to that SKU and store (the two
  drill-through fields are `dim_producto[sku_id]` and `dim_tienda[tienda_id]`). The
  **Back** button (top left) returns to the summary. That page is not synced with the
  other slicers, so the page 1 choice is not lost.
- **Help tooltips.** Hovering over any card shows a plain-language explanation with
  the current figure ("Ahora: …", "Now: …"). They are text measures in the *6 Ayuda*
  folder (for example `Ayuda Fill rate`), so they update with the filters.

---

### 2. Page by page

#### Page 1 · Executive summary

**Goal:** in ten seconds, know how much to order this Monday, how many products are
at risk and whether the forecast is reliable. **Business question:** how much do I
order, and where do I start?

**Page filters:** `dim_politica[tipo] = servicio_calibrado` (the recommended policy,
"Servicio 95 %") and `dim_modelo[es_campeon] = True` (LightGBM). They are page-level
because this page compares neither policies nor models: everything shown is what
would actually be used.

| Visual | What it shows | How to read it and conclusion |
|---|---|---|
| Title (card) | Measure `Título Esta semana` | "This Monday we need to order 34,536 units for $71.6k". The week's decision in one sentence. |
| Card **Pedido recomendado ($)** (recommended order) | Sum of `importe_pedido` (at purchase cost) on the latest order date | **$71.6k**. The tooltip adds the units (34,536). The money to commit this Monday. |
| Card **Acierto de la previsión** (forecast accuracy) | 1 − WAPE of the champion model | **69.4%** (WAPE 30.6%). A positive way of stating the error; page 2 explains it. |
| Card **Fill rate** | Units served / demand in the test-year simulation | **98.3%**: out of every 100 units customers wanted, about 98 were served. Confirms the policy does not leave customers empty-handed. |
| Card **Productos urgentes (tienda-SKU)** (urgent products, store-SKU) | Measure `Productos urgentes`: store-product pairs whose stock lasts under 7 days at forecast sales | **23**. They will run out before the order arrives (1-week lead time), so order them first. Split 8 in CA_1, 8 in TX_1 and 7 in WI_1 (computed from `output/powerbi/fact_pedido.parquet`). Counted per store-SKU because the same product can be fine in one store and short in another. |
| Lines **Ventas reales vs. previstas (unidades por semana)** (actual vs forecast sales, units per week) | Axis `semana_inicio`; `Real backtest` ("Ventas reales"), `Previsión (pasado)` and `Previsión (futuro)` (both are the P50, split at the last week with actual sales, 16/05/2016) | Visual filter: `semana_inicio` on or after **01/02/2016**. Shows the last 16 weeks with actual sales and the forecast for the next 4 (23/05 to 13/06/2016) as a continuation. If both lines move together in the past, the future part is reasonable to trust. A fixed date is used because a "relative date" filter counts from today and, since the data ends in May 2016, it would leave the chart empty. |
| Columns **Cuánto comprar por categoría** (how much to buy by category) | Axis `categoria`; measure `Pedido recomendado ($)`, largest first | FOODS $42.3k, HOUSEHOLD $19.7k, HOBBIES $9.5k. Shows where the order money goes: almost 6 of every 10 dollars are food. |
| Table **Productos a punto de agotarse (uds)** (products about to run out) | Store, SKU, `Días de cobertura` (days of cover), stock and order (units); visual filter `Estado = Urgente`; sorted by days of cover, lowest first | The 23 urgent pairs, starting with the one that runs out first. It is Monday's work list. The subtitle reminds the user of the gesture: right-click → Drill through to see the product sheet. |

#### Page 2 · Forecast and accuracy

**Goal:** show that the LightGBM forecast beats the simple methods and that its
uncertainty range is well built. **Business question:** why do I trust the forecast?

**No model page filter**, on purpose: the bar chart needs all four models. So the
champion filter goes **on each visual** that needs it.

| Visual | What it shows | How to read it and conclusion |
|---|---|---|
| Title | `Título Fiabilidad` | "The forecast gets 7 out of 10 units right and beats the simple methods". |
| Card **WAPE** (visual filter `es_campeon = True`) | Σ\|actual − P50\| / Σ actual, backtest only | **30.6%**: for every 100 units sold, the weekly forecast per product and store is off by about 31. The strictest error, product by product. |
| Card **Mejora vs media móvil** (improvement vs moving average; same filter) | (moving-average WAPE − WAPE) / moving-average WAPE | **+11.1%**: LightGBM makes 11% less error than "the average of the last 4 weeks", the hardest simple rule to beat. |
| Card **Sesgo** (bias; same filter) | Σ(P50 − actual) / Σ actual | **−3.5%**: the central forecast falls slightly short. Not serious, because the order is based on the P95, not the P50, which adds a buffer. |
| Card **Cobertura P90** (P90 coverage; same filter) | % of weeks where sales stayed below the P90 | **88.9%**, very close to the ideal 90%: the "high" range of the forecast is honest, which is what makes it usable for ordering. |
| Bars **WAPE por modelo** (WAPE by model) | Axis `dim_modelo[Nombre modelo]`; measure `WAPE`; largest first | Naive estacional (seasonal naive) 55.1%, Holt-Winters 40.0%, Media móvil 4 sem. (4-week moving average) 34.4%, LightGBM 30.6% (`output/prevision/metricas_global.csv`). The calculated column `Nombre modelo` gives readable names on the axis instead of internal ones (`media_movil_4`). Repeating last year is the worst method; the chosen model is the best of the four. |
| Lines **WAPE por horizonte semanal** (WAPE by weekly horizon) | Axis `horizonte_semanas` (1 to 4); measure `WAPE`; visual filter `es_campeon = True` | Champion only: **26.5% at 1 week**, 30.0% at 2, 32.1% at 3 and **33.7% at 4 weeks** (`output/prevision/metricas_por_horizonte.csv`). The further ahead, the larger the error; that is why the order is reviewed every Monday with the latest forecast. |

The **demand pattern** slicer (smooth, intermittent, erratic) shows that products
with irregular sales are harder to forecast.

#### Page 3 · Ordering policy and stock

**Goal:** justify the way of ordering. **Business question:** why this policy and not
the usual rule or another one?

This page compares the **6 policies** in `dim_politica` (P50, P80, P90, Servicio 95 %,
Mínimo coste [minimum cost] and Regla simple +80 % [simple rule]), simulated over the
52 test weeks. So there is **no policy page filter**; the cards about the
recommended policy carry their own filter and say so in their name: "(política
calibrada)" (calibrated policy).

| Visual | What it shows | How to read it and conclusion |
|---|---|---|
| Title | `Título Por qué` | "With the recommended method we get the same service with $38k less stock". |
| Card **Ahorro de stock vs método anterior ($)** (stock saving vs previous method) | Average stock of the simple rule − average stock of "Servicio 95 %" (the measure fixes both policies, no filter needed) | **$38.0k** (157.2k$ − 119.2k$): 24% less money sitting in the warehouse each week. |
| Card **Ahorro vs regla simple ($) (política calibrada)** (saving vs simple rule) | Total cost of the simple rule − total cost of the filtered policy; visual filter `tipo = servicio_calibrado` | **$18.5k** per year (83.2k$ − 64.7k$), 22% less. Without the filter the card would mix the 6 policies and give a meaningless number. |
| Card **Nivel de servicio de ciclo (política calibrada)** (cycle service level) | % of weeks with demand and no lost unit; same filter | **96.3%**, the same as the simple rule (96.3%). Proof that the saving is not paid for with more stock-outs. |
| Scatter **Inversión en stock vs. nivel de servicio** (stock investment vs service level) | Details `etiqueta`; X `Stock medio ($)`; Y `Nivel de servicio de ciclo`; size `Coste total política ($)`; reference line at 95% (subtitle "Mínimo de 95 % de servicio"); bubbles green if they reach 95% and grey if not (measure `Color stock vs servicio`) | Each bubble is a policy. Higher and further left is better. "Servicio 95 %" (96.3%, 119.2k$) and the simple rule (96.3%, 157.2k$) sit at the same height, but the simple rule is much further right. P50, P80 and P90 are grey, below 95%; "Mínimo coste" reaches 99.1% at the price of 170.7k$ of stock. |
| Stacked bars **Desglose del coste: almacenaje vs. ventas perdidas** (cost breakdown: holding vs lost sales) | Axis `etiqueta`; `Coste de mantenimiento ($)` + `Margen perdido ($)` | P50 holds little stock (13.6k$) but loses 311.2k$ of margin; "Mínimo coste" barely loses sales (9.6k$) but pays 42.7k$ in holding. "Servicio 95 %" balances both (29.8k$ + 34.9k$). |
| Matrix by policy | Rows `etiqueta` ("Política"); cycle service, fill rate, average stock, total cost, extra cost vs minimum cost, saving vs simple rule; sorted by saving | The reference table with every figure. **No total row**, because adding up six mutually exclusive alternatives means nothing. "Mínimo coste" is the cheapest (+31.0k$ saving) but ties up much more stock; "Servicio 95 %" costs 12.4k$ more than the minimum and meets the target with the least stock. |

#### Page 4 · SKU detail

**Goal:** review any product, or group of products, in a store. **Business
question:** how much is left, how much do I order and how much do I expect to sell?

It is a normal page, **without drill-through**: it is filtered with its **Tienda**
(store, synced with pages 1 and 2) and **SKU** slicers. **Page filters:**
`tipo = servicio_calibrado` and `es_campeon = True`, as on page 1.

| Visual | What it shows | How to read it and conclusion |
|---|---|---|
| Title | `Título Producto` | Adapts to the selection: "<SKU> en <store>: …" with one product, "N productos en <store>: …" with several, and "Todos los productos en todas las tiendas: esperamos vender unas 31.547 unidades por semana" (all products in all stores: we expect to sell about 31,547 units per week) with no filter (average P50 over the 4 future weeks). |
| Card **Stock disponible (uds)** (available stock) | Stock on the latest order date | Unfiltered total: **64,376 units**. With one product, what is in the warehouse now. |
| Card **Días de cobertura** (days of cover) | Available stock / forecast daily sales (P50) | How many days the stock lasts. Under 7 = runs out before the order arrives. |
| Card **Pedido recomendado (uds)** (recommended order, units) | Recommended quantity last Monday | Total: **34,536 units**; with one product, how much to order of it. |
| Card **Estado** (status) | Traffic light: Urgente (< 7 days), Pronto (7 to 14, soon), Bien (≥ 14, fine) | The decision summarised for the selection. |
| Lines **Real backtest, Previsión P50 y Previsión P95 (un SKU)** | Axis `semana_inicio`; `Real backtest` ("Ventas reales"), `Previsión P50` and **`Previsión P95 (un SKU)`** | The whole forecast period (25/05/2015 → 13/06/2016). The P95 line is the "safe" amount that covers 95 of 100 weeks. **It only appears with a single product**: the measure uses `HASONEVALUE(sku_id)` because adding up several products' P95 does not give the P95 of the total (it is greatly overstated: about 50k versus about 31k for the P50, since not every product has its high week at the same time). |
| **Next 4 weeks** table | `Semana`, `Previsión P50`, `Previsión P95` titled **"P95 suma SKU"** (sum of SKU P95); visual filter `fact_prevision[tipo] = futuro` | With one product, the forecast week by week. With several or none it shows the total (P50 30,374 to 32,209 units per week) and the sum of P95s (48,461 to 53,586); the "suma SKU" title warns that this sum is not a real P95 of the total. |
| Product sheet table | `Precio medio` (reference price), `Categoría`, `Clase` (ABC), `Patrón` (pattern) | Context: whether it is an important product (class A) and whether its sales are regular or erratic (and so harder to forecast). |

#### Hidden page · Urgent SKU detail

**Goal:** see the sheet of an urgent product without leaving the Monday workflow. It
is hidden from the page tabs and **can only be reached by right-click → Drill
through** from the "Productos a punto de agotarse" table on page 1. It receives the
SKU and store of the chosen row, keeps the same policy and model filters as page 4
and has the **Back** button to return to the summary. Its visuals are the same as
page 4 (title, four cards, lines with P95, next-4-weeks table and product sheet), so
it always shows one product in one store: the P95 line appears and the status reads
"Urgente".

---

### 3. Design decisions

- **Two detail pages.** The hidden one serves the "I see an urgent product → open it
  → go back" flow, and the visible one lets you explore any product without going
  through the summary. Keeping them apart stops the drill-through page from being
  stuck on an old selection when opened from the page tabs.
- **Visual filters instead of page filters when the page compares.** On page 2 the
  bars need all 4 models, and on page 3 the scatter, bars and matrix need all 6
  policies. A page filter would leave only one. So the champion model or the
  calibrated policy is fixed only on the cards, and the card name says so ("(política
  calibrada)") so it can be understood without opening the filter pane.
- **Compare policies at equal service.** Ordering more always gives more service, so
  comparing costs without matching service is misleading. The simple rule and the
  recommended policy were calibrated to reach 95% in validation and then measured in
  test (both give 96.3%). Interpolating both curves at exactly 95%
  (`output/politica/comparacion_igual_servicio.csv`) the saving is 22% in stock and
  18% in cost; without interpolation, 24% and 22%.
- **Business vocabulary.** Titles that state the conclusion, readable model names and
  plain-language tooltips, because the person deciding the order does not need to
  know what a WAPE or a quantile is.
- **P95 is not summed.** Hence the `Previsión P95 (un SKU)` measure in the chart and
  the "P95 suma SKU" title in the table.
- **Explicit measures.** The model does not allow summing columns without a measure,
  to avoid adding up prices or quantiles by mistake.

### 4. Known limitations

- **With no product chosen, the page 4 cards aggregate everything**: days of cover
  come out at 14.3 (computed from `fact_pedido.parquet`) and status "Bien", even
  though there are 23 urgent pairs. Those cards make sense with one product and one
  store; the page 1 table is there for the urgent ones.
- **"Today" is fixed**: the latest order is 23/05/2016, because the M5 data ends on
  22/05/2016. The page 1 date filter is a fixed date for the same reason.
- **Service and cost figures come from a simulation** of the test year with the
  project's own assumptions (cost 60% of price, holding 25% per year, one-week lead
  time), not from a real warehouse.
- **Page 3 cannot be filtered** by store or category.
