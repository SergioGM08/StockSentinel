# StockSentinel · Guía del modelo Power BI

Esta guía es una referencia para tener a mano mientras se montan los visuales del informe. Explica qué contiene cada tabla, cómo se relacionan, cómo se calcula cada KPI y qué conviene vigilar en cada página.

Todas las cifras de ejemplo son las reales del modelo a 08/12/2026 (actualizadas tras las correcciones de la simulación; ver `docs/cambios.md`). Datos: M5 (Walmart), tiendas CA_1, TX_1 y WI_1, 3 categorías y 500 SKU comunes. Los importes van en dólares ($).

---

## 1. La idea en una frase

Hay **cuatro tablas de hechos**, que contienen lo que pasó o lo que se calculó, y **cinco dimensiones**, que sirven para filtrar y agrupar. Además, la tabla **_Medidas** reúne todos los KPI.

```
                   dim_fecha   dim_producto   dim_tienda
                        \            |            /
                         \           |           /
   fact_ventas  ←─────────┼──────────┼──────────┤
   fact_prevision ←───────┼──────────┼──────────┤ ←── dim_modelo
   fact_pedido    ←───────┼──────────┼──────────┤ ←── dim_modelo, dim_politica
   fact_simulacion_stock ←┴──────────┴──────────┘ ←── dim_politica
```

- **Fecha, producto y tienda** filtran los cuatro hechos.
- **Modelo** solo filtra `fact_prevision` y `fact_pedido`.
- **Política** solo filtra `fact_simulacion_stock` y `fact_pedido`.

Regla práctica: si pones un segmentador de **política** en una página de **precisión**, no hace nada, porque esas tablas no están relacionadas. Lo mismo ocurre con **modelo** en la página de política.

---

## 2. Las tablas, una a una

### 2.1 Dimensiones (para filtrar y agrupar)

| Tabla | Filas | Una fila por… | Columnas útiles en visuales |
|---|---|---|---|
| **dim_fecha** | 1.967 | día (31/01/2011 → 2016) | `fecha`, `semana_inicio`, `anio`, `nombre_mes` (ya ordenado por `mes`), `trimestre`, `dia_semana` (ordenado lunes→domingo), `evento`, `tipo_evento`, `es_festivo`, `snap_CA/TX/WI` |
| **dim_producto** | 500 | SKU | `sku_id`, `categoria` (FOODS, HOUSEHOLD, HOBBIES), `departamento`, `clase_abc`, `patron_demanda`, `precio_medio`, `coste_unitario` |
| **dim_tienda** | 3 | tienda | `tienda_id` (CA_1, TX_1, WI_1), `estado` |
| **dim_modelo** | 4 | modelo de previsión | `modelo`, `descripcion`, `es_campeon` (TRUE solo en lightgbm) |
| **dim_politica** | 6 | política de pedido | `etiqueta` (ya ordenada por `orden`), `tipo`, `cuantil_objetivo`, `es_objetivo` (TRUE en "Servicio 95 %") |

Detalles que conviene saber:

- **dim_fecha** está marcada como tabla de fechas, así que las funciones de inteligencia de tiempo funcionan. La columna `semana_inicio` es el lunes de cada semana y es la que debe usarse para agrupar por semana.
- **clase_abc** reparte los productos por importe vendido acumulado: A hasta el 80 % (291 SKU), B hasta el 95 % (140) y C el resto (69).
- **patron_demanda** sigue la clasificación de Syntetos-Boylan sobre la demanda semanal: suave (459), intermitente (31) y errática (10). Sirve para explicar por qué algunos SKU se prevén peor.
- **precio_medio** es el **precio de referencia**: la media del precio del SKU solo hasta el 25/05/2014 (antes del primer lunes simulado), para no usar precios del futuro. **coste_unitario** es el 60 % de ese precio y **lead_time_semanas** vale 1. Son supuestos del proyecto (definidos en `src/supuestos.py`), no vienen en M5.
- **dim_modelo**:
  | modelo | Qué es |
  |---|---|
  | naive_estacional | Repite la venta de hace 52 semanas |
  | holt_winters | Suavizado exponencial con estacionalidad anual |
  | lightgbm | Gradient boosting con regresión cuantílica. Es el **campeón** y el único con P80/P90/P95 |
  | media_movil_4 | Media de las últimas 4 semanas. Es la referencia simple y la usa la regla simple de pedido |
- **dim_politica**:
  | etiqueta | tipo | Qué hace |
  |---|---|---|
  | P50 | cuantil_fijo | Pide hasta la previsión mediana. Es barata y tiene muchas roturas |
  | P80 / P90 | cuantil_fijo | Pide hasta el P80 / P90 de LightGBM. Son cuantiles, no niveles de servicio: dan un 86,5 % y un 93,0 % de servicio |
  | **Servicio 95 %** | servicio_calibrado | **Política objetivo** (`es_objetivo` = TRUE). LightGBM con el menor cuantil que llegó al 95 % de servicio en validación (sale el P95; `cuantil_objetivo` = 0,95) |
  | Mínimo coste | minimo_coste | Elige el cuantil por categoría (P99 en FOODS y HOBBIES, P99,5 en HOUSEHOLD) para minimizar mantenimiento + margen perdido |
  | Regla simple (+80%) | regla_simple | Media de 4 semanas + 80 %, colchón calibrado en validación al mismo 95 %. Es la **referencia** con la que se compara todo |

### 2.2 Hechos (los datos)

| Tabla | Filas | Una fila por… | Para qué sirve |
|---|---|---|---|
| **fact_ventas** | 2,6 M | día × producto × tienda | Ventas reales históricas: `unidades`, `importe`, `precio_venta` |
| **fact_prevision** | 336.000 | semana objetivo × producto × tienda × modelo × origen | Previsiones P50…P95 frente a lo real |
| **fact_simulacion_stock** | 468.000 | semana × producto × tienda × política | Qué habría pasado con el stock en el año de test con cada política |
| **fact_pedido** | 477.000 | lunes × producto × tienda × política | Pedido recomendado cada lunes; la última fecha es el pedido "de verdad" |

**fact_prevision.** Es la tabla más delicada.
- `tipo` = **backtest**: previsiones hechas en el pasado con 13 orígenes, uno cada 4 semanas (mayo 2015 → mayo 2016). Llevan `unidades_reales` y sirven para medir el error.
- `tipo` = **futuro**: la previsión de las 4 semanas siguientes al último dato. `unidades_reales` está vacía.
- `horizonte_semanas` (1–4) indica cuántas semanas antes se hizo la previsión. El error crece con el horizonte (lightgbm: 26,5 % a 1 semana, 30,0 % a 2, 32,1 % a 3 y 33,7 % a 4), y eso da para un buen visual.
- `fecha_origen` es el domingo en que se hizo la previsión, y `fold` el número de origen (0 en futuro).
- `prev_p80`, `prev_p90` y `prev_p95` **solo tienen valor en lightgbm**. En los otros tres modelos están vacías.
- La columna de fecha que se relaciona es `semana_key`, el **lunes** de la semana prevista. Por eso esta tabla solo se puede analizar por semana, mes o año: si filtras un martes concreto, sale vacío.

**fact_simulacion_stock.** Cubre 52 semanas de test (25/05/2015 → 16/05/2016) × 1.500 series × 6 políticas. Columnas: `stock_inicial`, `recepcion`, `demanda`, `unidades_servidas`, `unidades_perdidas`, `stock_final`, `pedido_emitido`, `stock_medio` (stock medio de la semana, el que se usa para valorar el stock) y `lanzado` (TRUE si el SKU ya estaba a la venta). Siempre se cumple que **servidas + perdidas = demanda**.

**fact_pedido.**
- `tipo` = **backtest** son los pedidos de cada lunes del test. `tipo` = **futuro** es **una sola fecha, el lunes 23/05/2016**: el pedido que habría que hacer "hoy".
- Columnas: `stock_disponible`, `en_transito`, `demanda_prev_horizonte` (2 semanas: plazo + revisión), `demanda_diaria_p50`, `cuantil_aplicado`, `stock_seguridad`, `nivel_objetivo`, `cantidad_recomendada` e `importe_pedido` (a coste).
- La relación es: **nivel_objetivo = demanda_prev_horizonte + stock_seguridad**, y **cantidad_recomendada ≈ nivel_objetivo − stock_disponible − en_transito**, redondeada hacia arriba y nunca negativa.

---

## 3. Relaciones

Son 16, todas **varios a uno (\*:1)** desde el hecho hacia la dimensión, con **filtro en una sola dirección** (la dimensión filtra al hecho).

| Hecho | Columna | → Dimensión | Columna |
|---|---|---|---|
| fact_ventas | fecha_key | dim_fecha | fecha_key |
| fact_prevision | semana_key | dim_fecha | fecha_key |
| fact_simulacion_stock | semana_key | dim_fecha | fecha_key |
| fact_pedido | fecha_pedido_key | dim_fecha | fecha_key |
| los 4 hechos | producto_key | dim_producto | producto_key |
| los 4 hechos | tienda_key | dim_tienda | tienda_key |
| fact_prevision, fact_pedido | modelo_key | dim_modelo | modelo_key |
| fact_simulacion_stock, fact_pedido | politica_key | dim_politica | politica_key |

- Las claves (`*_key`) están **ocultas** en los hechos. Para filtrar, usa siempre las columnas de las dimensiones.
- No hay relaciones entre hechos. Para comparar ventas con previsión, usa `unidades_reales` de `fact_prevision`, que ya viene al grano semanal, y no `fact_ventas`.
- El modelo tiene activado **"no usar medidas implícitas"**. Arrastrar una columna numérica a un gráfico no la suma: hay que usar las medidas de **_Medidas**. Así se evita sumar cosas que no deben sumarse, como precios o cuantiles.

---

## 4. Los KPI: cómo se calculan y cómo leerlos

Las medidas están en **_Medidas**, repartidas en 4 carpetas.

### 4.1 Ventas
| Medida | Cálculo | Ejemplo |
|---|---|---|
| Unidades vendidas | Suma de `fact_ventas[unidades]` | — |
| Ventas ($) | Suma de `fact_ventas[importe]` | — |

### 4.2 Precisión (solo filas de backtest)

**WAPE** (error absoluto ponderado):

```
WAPE = Σ |real − P50| / Σ real
```

Es "cuánto me equivoco en proporción a lo que vendo". Se prefiere al MAPE porque no se dispara con las semanas de venta cero.

| modelo | WAPE | Sesgo | Mejora vs media móvil | Mejora vs naive | Cobertura P90 |
|---|---|---|---|---|---|
| **lightgbm** | **30,6 %** | −3,5 % | **11,1 %** | 44,4 % | **88,9 %** |
| media_movil_4 | 34,4 % | −0,6 % | 0 % | 37,5 % | — |
| holt_winters | 40,0 % | +0,8 % | −16,1 % | 27,5 % | — |
| naive_estacional | 55,1 % | +4,7 % | −60,0 % | 0 % | — |

- **Sesgo** = Σ(P50 − real) / Σ real. Si es positivo, el modelo prevé de más; si es negativo, de menos. Lightgbm infraprevé un 3,5 %.
- **Mejora vs media móvil** = (WAPE media móvil − WAPE) / WAPE media móvil. Es la **comparación honesta**: la media móvil es la referencia simple más difícil de batir. La mejora frente al naive (44 %) es real, pero queda inflada porque el naive es muy malo.
- **Cobertura P90** = % de semanas en que lo real quedó **por debajo** del P90. Lo ideal es un 90 %, y salen 88,9 %, así que está bien calibrado. Solo existe para lightgbm.
- Las medidas `WAPE naive` y `WAPE media móvil` ignoran el filtro de modelo a propósito. Por eso en una tabla por modelo muestran el mismo valor en todas las filas.

### 4.3 Política (simulación del año de test)

| Política | Servicio de ciclo | Fill rate | Stock medio | Coste total | Ahorro vs regla simple |
|---|---|---|---|---|---|
| P50 | 66,2 % | 86,2 % | 54,4 k$ | 324,7 k$ | −241,5 k$ |
| P80 | 86,5 % | 94,5 % | 81,6 k$ | 139,8 k$ | −56,6 k$ |
| P90 | 93,0 % | 97,0 % | 100,3 k$ | 88,7 k$ | −5,4 k$ |
| **Servicio 95 %** | **96,3 %** | **98,3 %** | **119,2 k$** | **64,7 k$** | **+18,5 k$** |
| Mínimo coste | 99,1 % | 99,5 % | 170,7 k$ | 52,3 k$ | +31,0 k$ |
| Regla simple (+80%) | 96,3 % | 97,9 % | 157,2 k$ | 83,2 k$ | 0 |

- **Fill rate** = unidades servidas / demanda. Mide qué parte de la demanda se atendió.
- **Nivel de servicio de ciclo** = % de filas semana-producto-tienda **con demanda** (`demanda` > 0 y `lanzado` = TRUE) **sin ninguna unidad perdida**. Las semanas sin demanda no cuentan, porque en ellas no se puede romper. Es más exigente que el fill rate.
- **Stock medio ($)** = media semanal de Σ(stock_medio × coste_unitario). Es el capital inmovilizado durante la semana, no solo el domingo.
- **Coste de mantenimiento ($)** = Σ stock_medio × coste_unitario × 25 % / 52.
- **Margen perdido ($)** = Σ unidades_perdidas × (precio − coste). Es lo que se deja de ganar por las roturas.
- **Coste total política ($)** = mantenimiento + margen perdido. Es el KPI para comparar políticas.
- **Ventas perdidas ($)** = unidades perdidas × precio. Es el ingreso perdido, no el margen.
- **Sobrecoste vs mínimo coste ($)** y **Ahorro vs regla simple ($)** comparan cada política con esas dos referencias, ignorando el filtro de política.

DAX de las tres medidas que cambiaron:

```DAX
Nivel de servicio de ciclo =
VAR evaluables =
    CALCULATETABLE ( fact_simulacion_stock,
        fact_simulacion_stock[lanzado] = TRUE (), fact_simulacion_stock[demanda] > 0 )
RETURN
    DIVIDE ( COUNTROWS ( FILTER ( evaluables, fact_simulacion_stock[unidades_perdidas] = 0 ) ),
             COUNTROWS ( evaluables ) )

Stock medio ($) =
AVERAGEX ( VALUES ( dim_fecha[semana_inicio] ),
    CALCULATE ( SUMX ( fact_simulacion_stock,
        fact_simulacion_stock[stock_medio] * RELATED ( dim_producto[coste_unitario] ) ) ) )

Coste de mantenimiento ($) =
SUMX ( fact_simulacion_stock,
    fact_simulacion_stock[stock_medio] * RELATED ( dim_producto[coste_unitario] ) * 0.25 / 52 )
```

**La historia que cuentan estas cifras:** con el mismo servicio de ciclo que la regla simple (96,3 %, las dos calibradas al 95 % en validación), la política "Servicio 95 %" necesita **38,0 k$ menos de stock (−24 %)** y ahorra **18,5 k$** al año (−22 %). Interpolando las dos curvas al 95 % exacto, el ahorro de stock es del 22 %. La política de mínimo coste ahorra todavía más, pero inmoviliza **170,7 k$** de stock.

### 4.4 Pedido (último lunes, 23/05/2016)

Todas estas medidas miran **solo la última fecha de pedido**, aunque haya un filtro de fechas en la página.

| Medida | Cálculo |
|---|---|
| Pedido recomendado (uds / $) | Suma de `cantidad_recomendada` / `importe_pedido` en la última fecha |
| Stock disponible (uds) | Stock en la última fecha |
| Días de cobertura | stock_disponible / demanda_diaria_p50 |
| SKU en riesgo (< plazo) | Número de productos con días de cobertura < 7 × lead time, es decir, que no aguantan hasta que llegue el pedido |

Con la política "Servicio 95 %" salen 34.536 unidades a pedir y 1 SKU en riesgo (cuenta productos sumando las 3 tiendas). La tarjeta de la página 1 usa en su lugar `Productos urgentes`, que cuenta combinaciones tienda-SKU con menos de 7 días de stock: 23.

---

## 5. Página a página (diseño del informe)

El informe tiene **4 páginas** y está guardado como proyecto `.pbip` (`PowerBI/StockSentinel.Report/definition`, un `page.json` y un `visual.json` por visual). Se abre en la página 1. La vista general de cada página, con la tabla de filtros, está en `PowerBI/guia_vistas_powerbi.html`; qué historia cuenta cada visual está en `docs/informe_powerbi.md`.

Reglas de diseño:

- **El titular de cada página dice la conclusión** ("Este lunes toca pedir 34.536 unidades por $71,6 k"), no el tema. Es una tarjeta (nueva) sin etiqueta con una medida de texto (`Título …`), así que cambia con los datos y con los segmentadores.
- **Cada tarjeta lleva su ayuda**: la medida `Ayuda …` correspondiente está en el pozo **Información sobre herramientas**, de modo que al pasar el ratón se lee qué es la cifra, cómo leerla y su valor actual.
- **Pocos visuales y grandes**: 3 o 4 tarjetas y 2 o 3 gráficos por página, con segmentadores de tienda y categoría a la derecha.
- **Política y modelo fijados con filtros, no con segmentadores**: quien hace los pedidos no tiene que elegir método. Donde no se comparan políticas se fija "Servicio 95 %" (`dim_politica[tipo]` = servicio_calibrado) y donde no se comparan modelos, el campeón (`dim_modelo[es_campeon]` = True).

**Filtros (resumen).** En las **páginas 1 y 4** hay dos filtros de página: `dim_politica[tipo]` = servicio_calibrado y `dim_modelo[es_campeon]` = True. En las **páginas 2 y 3** no hay filtro de página de política ni de modelo, porque esas páginas comparan modelos o políticas; los filtros van en las tarjetas que necesitan un solo valor.

| Página | Filtro de página | Filtros de visual |
|---|---|---|
| 1 · Resumen ejecutivo | `tipo` = servicio_calibrado; `es_campeon` = True | Líneas: `semana_inicio` ≥ 01/02/2016 (últimas 16 semanas, filtrado avanzado) |
| 2 · Previsión y precisión | Ninguno de modelo ni de política | Las 4 tarjetas: `es_campeon` = True |
| 3 · Política de pedido y stock | Ninguno de política | Tarjetas "Nivel de servicio de ciclo" y "Ahorro vs regla simple ($)": `tipo` = servicio_calibrado |
| 4 · Detalle por SKU | `tipo` = servicio_calibrado; `es_campeon` = True; obtener detalles con `sku_id` + `tienda_id` | Tabla de próximas semanas y tabla de datos del producto: `fact_prevision[tipo]` = futuro |

### 5.0 Lo que el informe añade al modelo

**Columnas calculadas con nombres legibles** (para ejes y leyendas):

```DAX
-- en dim_modelo: nombres de los modelos, para el eje de barras de la página 2
Nombre modelo =
SWITCH ( dim_modelo[modelo],
    "naive_estacional", "Naive estacional",
    "media_movil_4", "Media móvil 4 sem.",
    "holt_winters", "Holt-Winters",
    "lightgbm", "LightGBM",
    dim_modelo[modelo] )

-- en dim_modelo: nombres en lenguaje de negocio (disponibles, no usados en el informe actual)
Nombre operaciones =
SWITCH ( dim_modelo[modelo],
    "lightgbm", "Previsión actual",
    "media_movil_4", "Media de 4 semanas",
    "holt_winters", "Método estacional",
    "naive_estacional", "Repetir el año pasado",
    dim_modelo[modelo] )

-- en dim_politica
Nombre operaciones =
SWITCH ( dim_politica[tipo],
    "servicio_calibrado", "Método recomendado",
    "regla_simple", "Método anterior (media + 80 %)",
    "minimo_coste", "Máximo servicio",
    SWITCH ( dim_politica[cuantil_objetivo],
        0.5, "Pedir solo lo previsto",
        0.8, "Previsto + colchón pequeño",
        0.9, "Previsto + colchón medio",
        dim_politica[etiqueta] ) )
```

**Medidas de la carpeta "5 Operaciones"** (las que usa el informe):

```DAX
Acierto de la previsión = 1 - [WAPE]

-- Tienda-producto con stock para menos de 7 días en el último lunes (filtra UNA política)
Productos urgentes =
VAR _ult = [Última fecha de pedido]
RETURN COUNTROWS ( FILTER ( CALCULATETABLE ( fact_pedido, fact_pedido[fecha_pedido_key] = _ult ),
    fact_pedido[demanda_diaria_p50] > 0
        && fact_pedido[stock_disponible] < 7 * fact_pedido[demanda_diaria_p50] ) ) + 0

-- Semáforo de un producto-tienda
Estado =
VAR d = [Días de cobertura]
RETURN SWITCH ( TRUE (), ISBLANK ( d ), BLANK (), d < 7, "Urgente", d < 14, "Pronto", "Bien" )

Ahorro de stock vs método anterior ($) =
CALCULATE ( [Stock medio ($)], REMOVEFILTERS ( dim_politica ), dim_politica[tipo] = "regla_simple" )
    - CALCULATE ( [Stock medio ($)], REMOVEFILTERS ( dim_politica ), dim_politica[tipo] = "servicio_calibrado" )

Previsión próximas semanas (media) =
CALCULATE (
    AVERAGEX ( VALUES ( dim_fecha[semana_inicio] ), [Previsión P50] ),
    fact_prevision[tipo] = "futuro", dim_modelo[es_campeon] = TRUE () )
```

La carpeta también tiene medidas que el informe actual no usa, pero que sirven para otras vistas: `Acierto (de 10)`, `Clientes bien atendidos (de 100)`, `Semanas sin agotar (de 100)`, `Productos pronto` (7 a 14 días de stock), `Productos bien` (14 días o más), `Dinero parado en almacén ($)` y `Título Qué pedir`. Comprobación con "Servicio 95 %": 23 urgentes, 560 pronto y 909 bien.

**Titulares dinámicos** (carpeta `5 Operaciones\Títulos`):

```DAX
Título Esta semana =        -- página 1
"Este lunes toca pedir " & FORMAT ( [Pedido recomendado (uds)], "#,0" )
    & " unidades por $" & FORMAT ( [Pedido recomendado ($)] / 1000, "#,0.0" ) & " k"

Título Fiabilidad =         -- página 2
"La previsión acierta " & CALCULATE ( [Acierto (de 10)], dim_modelo[es_campeon] = TRUE () )
    & " unidades y mejora a los métodos sencillos"

Título Por qué =            -- página 3
"Con el método recomendado tenemos el mismo servicio con $"
    & FORMAT ( [Ahorro de stock vs método anterior ($)] / 1000, "#,0" ) & " k menos de stock"

Título Producto =           -- página 4
SELECTEDVALUE ( dim_producto[sku_id], "Elige un producto" ) & " en "
    & SELECTEDVALUE ( dim_tienda[tienda_id], "todas las tiendas" )
    & ": esperamos vender unas " & FORMAT ( [Previsión próximas semanas (media)], "#,0" ) & " unidades por semana"
```

Cómo poner un titular: una **tarjeta (nueva)** sin etiqueta de categoría, con la medida de título, a 28 pt.

**Textos de ayuda (carpeta `6 Ayuda`).** Hay una medida de texto `Ayuda <medida>` por cada tarjeta (por ejemplo `Ayuda WAPE`, `Ayuda Fill rate`, `Ayuda Días de cobertura`, `Ayuda Estado`). Cada una explica en lenguaje sencillo qué es la cifra, cómo se lee y qué valor es bueno, y termina con el valor actual ("Ahora: 30,6 %."). Respetan los filtros del visual. Para usarlas:
- **Al pasar el ratón por la tarjeta:** arrastra la medida `Ayuda …` al pozo **Información sobre herramientas** del visual (así está hecho en el informe).
- **En el icono "?" del encabezado:** Formato → General → Iconos del encabezado → activa **Ayuda**, y en su texto pulsa **fx** → Valor del campo → la medida `Ayuda …` (si tu versión no muestra **fx** ahí, usa el pozo de información sobre herramientas).

Si añades una medida de ayuda como tooltip a un gráfico, escribe el título a mano: si no, Power BI lo completa con "y Ayuda …".

### Página 1 · Resumen ejecutivo
**Para qué sirve:** en 10 segundos, cuánto pedir este lunes, cuántos productos están en riesgo y si la previsión es fiable.

- **Filtros de página:** `dim_politica[tipo]` = servicio_calibrado y `dim_modelo[es_campeon]` = True.
- **Titular:** `Título Esta semana` ("Este lunes toca pedir 34.536 unidades por $71,6 k").
- **Segmentadores:** tienda (`dim_tienda[tienda_id]`) y categoría (`dim_producto[categoria]`).
- **4 tarjetas:**
  - `Pedido recomendado ($)` con `Pedido recomendado (uds)` debajo: **$71,6 k / 34.536 uds**.
  - `Productos urgentes`, renombrada en el visual "Productos urgentes (tienda-SKU)", en rojo: **23** combinaciones tienda-producto con stock para menos de 7 días.
  - `Fill rate`: **98,3 %**.
  - `Acierto de la previsión` (1 − WAPE del campeón): **69,4 %**.
- **Gráfico de líneas** "Vendido" frente a "Previsto": eje `dim_fecha[semana_inicio]`, valores `Real backtest` y `Previsión P50`. Filtro de visual en `semana_inicio`: **filtrado avanzado** "es posterior o igual a 01/02/2016" (no sirve la fecha relativa, ver trampa 10).
- **Columnas agrupadas** "Pedido recomendado ($) por categoría": eje `dim_producto[categoria]`, valor `Pedido recomendado ($)`, tooltip `Ayuda Pedido recomendado ($)`.

### Página 2 · Previsión y precisión
**Para qué sirve:** demostrar que LightGBM mejora a la referencia simple (la media móvil de 4 semanas), cuánto se equivoca y que su rango alto (P90) está bien calibrado.

- **Sin filtro de página de modelo ni de política**: las barras tienen que ver los 4 modelos.
- **Titular:** `Título Fiabilidad`.
- **Segmentadores:** tienda, categoría y `dim_producto[patron_demanda]` (para ver cómo empeora el error en productos intermitentes o erráticos). No hay segmentador de política: aquí no filtraría nada.
- **4 tarjetas**, cada una con filtro de visual `es_campeon` = True (no como filtro de página): `WAPE` **30,6 %**, `Mejora vs media móvil` **+11,1 %**, `Sesgo` **−3,5 %** y `Cobertura P90` **88,9 %**.
- **Columnas agrupadas "WAPE por modelo"**: eje con el nombre legible del modelo (columna calculada `dim_modelo[Nombre modelo]`: LightGBM, Media móvil 4 sem., Holt-Winters, Naive estacional; en esta página técnica se usan los nombres de los modelos), valor `WAPE`, orden ascendente. Salen 30,6 %, 34,4 %, 40,0 % y 55,1 %.
- **Gráfico de líneas "WAPE por antelación"**: eje `fact_prevision[horizonte_semanas]` (1 a 4), valor `WAPE`. Para lightgbm el error crece de **26,5 %** a 1 semana a **33,7 %** a 4 semanas. Como la página no fija el modelo, el visual lleva su propio filtro `es_campeon` = True; sin él mezclaría los 4 modelos.

### Página 3 · Política de pedido y stock
**Para qué sirve:** mostrar que "Servicio 95 %" da el mismo servicio que la regla simple con unos 38 k$ menos de stock (−24 %) y un 22 % menos de coste, y compararla con el resto de políticas, incluida la de mínimo coste.

- **Sin filtro de página de política**: los gráficos comparan las 6. El filtro de modelo no hace falta (el modelo no filtra la simulación).
- **Titular:** `Título Por qué` ("…con $38 k menos de stock").
- **3 tarjetas:**
  - `Ahorro de stock vs método anterior ($)`: **38,0 k$**. La medida ya fija las dos políticas, no necesita filtro.
  - `Ahorro vs regla simple ($)`, con filtro de visual `tipo` = servicio_calibrado y nombre en el visual "Ahorro vs regla simple ($) (política calibrada)": **18,5 k$** al año (en la tarjeta, unos $19 k). Sin el filtro suma las 6 políticas y da −$670 k.
  - `Nivel de servicio de ciclo`, con el mismo filtro de visual y nombre "Nivel de servicio de ciclo (política calibrada)": **96,3 %**.
- **Dispersión "stock frente a servicio"**: detalles `dim_politica[etiqueta]`, X `Stock medio ($)`, Y `Nivel de servicio de ciclo`, tamaño `Coste total política ($)`. Enseña la curva: más stock da más servicio, y "Servicio 95 %" queda a la izquierda de la regla simple a la misma altura.
- **Barras apiladas "coste por política"**: eje `dim_politica[etiqueta]`, valores `Coste de mantenimiento ($)` + `Margen perdido ($)`. Se ve que las políticas baratas en stock pierden mucho margen por roturas.
- **Matriz de políticas**: filas `dim_politica[etiqueta]` (ordenada por `orden`, con los nombres P50, P80, P90, Servicio 95 %, Mínimo coste y Regla simple (+80%)); valores `Nivel de servicio de ciclo`, `Fill rate`, `Stock medio ($)`, `Coste total política ($)`, `Sobrecoste vs mínimo coste ($)` y `Ahorro vs regla simple ($)`. Debe reproducir la tabla de la sección 4.3.

### Página 4 · Detalle por SKU
**Para qué sirve:** ver qué pasa con un producto en una tienda y cuánto pedir de él. Es una página de **obtener detalles** (drill-through).

- **Filtros de página:** `tipo` = servicio_calibrado y `es_campeon` = True. **Campos de obtener detalles:** `dim_producto[sku_id]` y `dim_tienda[tienda_id]`. Desde un visual de otra página que muestre el producto (`sku_id`): clic derecho → **Obtener detalles → Detalle por SKU**. Ahora mismo ninguna de las páginas 1 a 3 muestra productos sueltos, así que lo habitual es abrir la página y elegir el producto con los segmentadores. Power BI añade el botón "Atrás" (arriba a la izquierda).
- **Segmentadores:** `sku_id` (con búsqueda) y tienda, para usar la página también sin venir de otra.
- **Titular:** `Título Producto` ("<sku_id> en <tienda>: esperamos vender unas N unidades por semana"; sin producto elegido dice "Elige un producto").
- **4 tarjetas:** `Stock disponible (uds)`, `Días de cobertura` (formato `0,0 "días"`), `Pedido recomendado (uds)` y `Estado` (Urgente, Pronto o Bien). Sin producto elegido muestran el total: **64.376 uds** de stock y **34.536 uds** a pedir.
- **Gráfico de líneas con banda:** eje `semana_inicio`; `Real backtest` ("Vendido"), `Previsión P50` ("Lo más probable") y `Previsión P95 (un SKU)` ("Para ir seguros"). Esta última solo se dibuja con un único `sku_id` en contexto: sumar el P95 de muchos productos no da el P95 del total, sale muy por encima. Como banda: Formato → Barras de error en `Previsión P50`, límite superior `Previsión P95 (un SKU)`, límite inferior `Previsión P50`, estilo "Área".
- **Tabla "Próximas semanas":** `semana_inicio` (como "Semana"), `Previsión P50` y `Previsión P95` (titulada "P95 suma SKU"), con filtro de visual `fact_prevision[tipo]` = futuro. Con varios productos, la columna P95 es la **suma** del P95 de cada SKU, no un P95 del total.
- **Tabla de datos del producto:** `categoria`, `clase_abc` ("Clase"), `patron_demanda` ("Patrón") y `precio_medio` ("Precio medio"). Se usa una tabla y no un cuadro de texto porque un cuadro de texto no cambia con el producto.

---

## 6. Trampas habituales (resumen)

1. **Política sin filtrar** en páginas de pedido o resumen: las cifras se suman 6 veces.
2. **Varios modelos a la vez** en un gráfico de unidades previstas: la línea suma los 4 modelos. Los WAPE sí se pueden ver por modelo sin problema, porque son ratios.
3. **Filtros que no filtran:** modelo en la página de política, o política en la de precisión.
4. **Día concreto en previsión o simulación:** estas tablas están en lunes, así que hay que agrupar por `semana_inicio`, mes o año.
5. **P80–P95 vacíos** fuera de lightgbm. Es normal, no es un error.
6. **Comparar ventas con previsión** usando `fact_ventas` en lugar de `unidades_reales`: los granos y los periodos no casan.
7. **Columnas numéricas arrastradas directamente:** no se agregan, porque las medidas implícitas están desactivadas. Usa medidas.
8. **Moneda:** todo va en dólares. Si cambias el formato, cámbialo en la medida, no en el visual.
9. **Filtro sin valor marcado:** un filtro de página o de visual que está en el panel pero sin ninguna casilla marcada no filtra nada. Mira que su cabecera diga "es servicio_calibrado" o "es True".
10. **Filtro de fecha relativa:** cuenta desde hoy, y los datos acaban en mayo de 2016, así que deja el visual vacío. Para "últimas 16 semanas" usa filtrado avanzado en `semana_inicio` (≥ 01/02/2016).

---

## 7. Comprobación rápida

Si después de tocar algo dudas, crea una tabla con `dim_politica[etiqueta]` y las medidas de política. Con "Servicio 95 %" debe salir **96,3 % de servicio de ciclo, 98,3 % de fill rate, 119,2 k$ de stock medio y 64,7 k$ de coste total** (son las cifras `control_p95` de `output/powerbi/_metadata.json`). En precisión, lightgbm debe dar **30,6 % de WAPE**. Si no salen esas cifras, revisa los filtros del visual o de la página.

En el informe de 4 páginas (`guia_vistas_powerbi.html`), con los filtros bien puestos deben salir: **pedido recomendado $71,6 k / 34.536 uds, 23 productos urgentes, stock disponible 64.376 uds, fill rate 98,3 %, servicio de ciclo 96,3 %, WAPE 30,6 % y mejora frente a la media móvil +11 %**.

## 8. Actualizar los datos

1. Con Claude Code, usa la skill **regenerar-y-validar**: ejecuta en orden datos, previsión, política y exportación, y compara las cifras de control con la ejecución anterior. A mano: `src/prevision`, `src/politica` y `python -m src.exportar.ejecutar`. Este último escribe `output/powerbi/` y falla si los KPI calculados con las fórmulas DAX no cuadran con la simulación.
2. En Power BI: **Inicio → Actualizar**.
3. Si mueves la carpeta del proyecto o lo abres en otro ordenador, cambia el parámetro **RutaPowerBI** en **Transformar datos → Editar parámetros** a la carpeta `output\powerbi\` de tu copia (con la barra final) y pulsa **Actualizar**. El valor guardado en el `.pbip` es la ruta del autor.

Documento de diseño completo: https://claude.ai/artifact/DUrbn89zuj3ujLpdwKeC1W
