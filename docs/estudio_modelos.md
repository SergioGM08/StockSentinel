# Estudio de los modelos de previsión

[Español](#español) · [English](#english)

---

## Español

Este documento compara los cuatro modelos de previsión de StockSentinel como lo
haría un analista ante un responsable de compras: qué problema se resuelve, cómo
funciona cada modelo, qué resultados da en un año que no vio al entrenar y por qué
se elige uno de ellos para decidir los pedidos.

Complementa a [prevision.md](prevision.md) (metodología) y a
[politica_pedido.md](politica_pedido.md) (cómo se usa la previsión para pedir).
Salvo que se diga otra cosa, las cifras salen de los ficheros de
`output/prevision/`. Algunas tablas (por rotación y por intermitencia) las he
calculado a partir de `output/prevision/previsiones.parquet` y se indica.

---

### 1. El problema: decidir cuánto pedir, no adivinar un número

Cada lunes, el comercio pide para cada producto (SKU) y tienda. Lo pedido llega el
lunes siguiente, así que el stock tiene que aguantar hasta que llegue el pedido de
la semana que viene. La pregunta de negocio no es "¿cuánto venderé?", sino
**"¿cuánto necesito tener para no quedarme sin stock casi nunca, sin llenar el
almacén?"**.

Una previsión de un solo número (la media o la mediana) no responde a eso. Si se
pide justo la mediana, por definición se vende más que eso **la mitad de las
semanas**: la mitad de las semanas hay roturas. Hace falta saber también **cuánto
puede desviarse la demanda**, y eso cambia mucho entre productos: un detergente
estable y un alimento con picos pueden tener la misma venta media y riesgos muy
distintos.

Por eso la previsión se pide **probabilística**, en forma de **cuantiles**:

- **P50** (mediana): la venta "central". La mitad de las semanas se vende menos.
- **P80, P90, P95**: cantidades que la demanda real no supera en el 80 %, 90 % o
  95 % de las semanas.

Con el P95, la decisión es directa: si tengo stock hasta el P95, solo me quedo corto
1 de cada 20 veces. La diferencia entre P95 y P50 es el **stock de seguridad** que
pide cada producto según su propio riesgo.

**Datos del estudio.** M5 (Walmart): 3 tiendas (CA_1, TX_1, WI_1), 500 SKU, 1.500
series semanales. Backtest con **13 orígenes** cada 4 semanas, del 24-05-2015 al
24-04-2016. En cada origen el modelo solo ve el pasado y prevé las 4 semanas
siguientes. En total, 52 semanas × 1.500 series = **78.000 previsiones por modelo**
(`metricas_global.csv`, columna `n`).

**Métricas** (error = previsión − real):

| Métrica | Qué mide |
|---|---|
| MAE | Unidades de error por semana y serie |
| WAPE | Suma de errores absolutos / suma de ventas reales. Es el error "en porcentaje del volumen" y no se dispara con semanas de 0 ventas |
| Sesgo | Suma de errores / suma de ventas. Positivo = prevé de más; negativo = prevé de menos |
| Cobertura Pq | % de semanas en que la venta real fue ≤ Pq. Un P90 bien calibrado cubre ~90 % |

---

### 2. Los cuatro modelos

#### 2.1 Naive estacional: "lo mismo que hace un año"

- **Cómo funciona.** La previsión de una semana es lo que se vendió en la misma
  semana del año anterior (52 semanas antes, mismo día de la semana).
- **Qué supone.** Que el año se repite: la estacionalidad anual domina y el nivel
  de ventas no cambia.
- **Implementación** (`src/prevision/modelos.py`, `naive_estacional`). Une cada
  semana objetivo con la semana t−52 de la historia conocida. Como t−52 siempre es
  anterior al origen, no puede haber fuga de datos. Si faltara esa semana, usa la
  última conocida.
- **Por qué está.** Es la **línea base mínima**. Si un modelo no la mejora, no
  aporta nada.

#### 2.2 Media móvil de 4 semanas: la regla del responsable de compras

- **Cómo funciona.** La previsión es la media de las 4 últimas semanas conocidas.
  Se usa el mismo valor para las semanas 1 a 4.
- **Qué supone.** Que el futuro próximo se parece al pasado reciente. Ignora la
  estacionalidad y los eventos, pero promediar filtra el ruido semanal.
- **Implementación** (`media_movil`). Toma las 4 últimas filas de cada serie en la
  historia cortada en el origen. Sin parámetros que estimar.
- **Por qué está.** Es la **referencia de negocio**: lo que haría a mano un
  comercio pequeño. También es la previsión central de la regla simple con la que
  se compara la política de pedido. Es la referencia que hay que batir de verdad.

#### 2.3 Holt-Winters: el clásico de series temporales

- **Cómo funciona.** Suavizado exponencial: mantiene tres componentes que se
  actualizan cada semana dando más peso a lo reciente: un **nivel** (cuánto se
  vende ahora), una **tendencia** (si sube o baja) y **52 índices estacionales**
  (cuánto se aparta cada semana del año de lo normal).
- **Qué supone.** Que la serie se describe bien con esos tres componentes y que el
  patrón estacional es estable de un año a otro.
- **Implementación** (`holt_winters`, con `statsmodels`):
  - Versión **aditiva**, porque hay semanas con 0 ventas y la multiplicativa exige
    valores positivos.
  - **Tendencia amortiguada**, para no proyectar sin freno una subida o bajada reciente.
  - Los 52 índices iniciales se estiman por descomposición (inicialización
    heurística) en lugar de optimizarlos, porque 52 parámetros más por serie harían
    el ajuste lento e inestable. Los parámetros de suavizado sí se optimizan.
  - Se ajusta **una serie cada vez** (1.500 ajustes por origen, en paralelo con
    `joblib`), solo con las semanas hasta el origen.
  - Si el ajuste falla o da valores no finitos, la serie cae al naive estacional.
    Las previsiones negativas se recortan a 0.
- **Por qué está.** Es el **modelo clásico estacional**: interpretable y estándar
  en la industria. Sirve para comprobar si modelar la estacionalidad explícitamente
  ayuda a este nivel de detalle.

#### 2.4 LightGBM cuantílico: el modelo de aprendizaje automático

- **Cómo funciona.** LightGBM construye muchos árboles de decisión pequeños; cada
  uno corrige los errores de los anteriores (*gradient boosting*). Es **un solo
  modelo global** para las 1.500 series, así que aprende patrones compartidos
  (por ejemplo, cómo reacciona la alimentación a los días SNAP, las ayudas
  alimentarias de EE. UU.) que una serie sola no tiene datos para aprender.
- **Qué supone.** Que la demanda futura se explica por el pasado reciente, el
  calendario, el precio y el tipo de producto, y que esa relación es parecida entre
  productos.
- **Cuantiles.** Se entrena un modelo por cuantil (0,5, 0,8, 0,9 y 0,95) con la
  **pérdida pinball**. Para el P95, quedarse corto penaliza 0,95 por unidad y
  pasarse 0,05: el mínimo de esa pérdida es justo el cuantil 95. Como cada cuantil
  se entrena aparte, a veces se cruzan; se fuerza P50 ≤ P80 ≤ P90 ≤ P95.
- **Implementación** (`lightgbm` en `modelos.py` y `src/prevision/variables.py`):
  - **Estrategia directa:** un modelo por horizonte (h = 1 a 4). Para el horizonte
    h, toda variable de la semana objetivo t se calcula con datos hasta t−h, que es
    lo último conocido en el origen. Así se evita la fuga de datos y no se encadenan
    previsiones (lo que acumularía errores).
  - **Variables:** últimas 4 semanas conocidas; misma semana del año anterior y la
    media con sus vecinas; medias móviles de 4, 8, 13 y 26 semanas; desviación
    típica de 8 semanas; % de semanas sin venta en las últimas 13; tendencia (media
    de 4 frente a media de 26); precio en el origen y precio relativo frente a la
    mediana del último año; calendario de la semana objetivo (semana del año, mes,
    número de eventos, días SNAP del estado, Navidad, Acción de Gracias, Super
    Bowl); tienda, SKU, departamento y categoría como categóricas.
  - **Sin fuga:** el precio de la semana objetivo **no** se usa (supondría conocer
    las promociones futuras). El calendario sí, porque se publica con antelación.
  - **Entrenamiento en cada origen:** ventana creciente con todas las semanas cuya
    venta ya se conoce en el origen y que tienen un año de historia (`lag_52`).
    Parámetros fijos: 400 árboles, tasa de aprendizaje 0,05, 63 hojas, mínimo 50
    filas por hoja, submuestreo del 80 % de filas y columnas, regularización L2 = 1,
    semilla 42.
  - Son 4 horizontes × 4 cuantiles = 16 modelos por origen.
- **Por qué está.** Es el **modelo de ML** del estudio y el único que da cuantiles
  de forma nativa, que es lo que necesita la política de pedido.

---

### 3. Resultados

#### 3.1 Resultado global (año de test, P50)

Fuente: `metricas_global.csv`.

| Modelo | MAE | WAPE | Sesgo | WAPE frente a media móvil |
|---|---|---|---|---|
| **LightGBM** | **6,15** | **30,6 %** | −3,5 % | **−11 %** |
| Media móvil 4 | 6,92 | 34,4 % | −0,6 % | referencia |
| Holt-Winters | 8,04 | 40,0 % | +0,8 % | +16 % |
| Naive estacional | 11,08 | 55,1 % | +4,7 % | +60 % |

LightGBM comete de media 6,2 unidades de error por semana y serie, frente a 6,9 de
la media móvil. Holt-Winters es peor que la media móvil, y el naive estacional
queda muy lejos.

**Constancia del resultado** (calculado con `metricas_por_serie.csv` y
`metricas_por_origen.csv`):

| Comparación | Resultado |
|---|---|
| LightGBM mejor que la media móvil | en **12 de 13 orígenes** y en el **78 %** de las 1.500 series (por MAE) |
| LightGBM mejor que Holt-Winters | en el 94 % de las series |
| Holt-Winters mejor que la media móvil | en **0 de 13 orígenes** y solo en el 17 % de las series |

El único origen en que LightGBM no gana es el del 28-02-2016 (WAPE 28,7 % frente a
28,4 % de la media móvil). No es un resultado de un solo periodo afortunado.

#### 3.2 Por horizonte

Fuente: `metricas_por_horizonte.csv` (WAPE).

| Horizonte | LightGBM | Media móvil | Holt-Winters | Naive est. | Mejora LightGBM vs media móvil |
|---|---|---|---|---|---|
| 1 semana | 26,5 % | 31,1 % | 34,6 % | 55,8 % | 14,9 % |
| 2 semanas | 30,0 % | 34,2 % | 39,5 % | 55,5 % | 12,1 % |
| 3 semanas | 32,1 % | 35,4 % | 41,6 % | 54,2 % | 9,3 % |
| 4 semanas | 33,7 % | 36,9 % | 44,0 % | 54,8 % | 8,8 % |

- Cuanto más lejos, más error, salvo el naive (que siempre mira un año atrás).
- La ventaja de LightGBM es mayor a 1 semana: ahí aprovecha mejor la información
  más reciente. A 4 semanas el pasado reciente pesa menos y se acerca a la media móvil.
- Holt-Winters se degrada más rápido (+9,4 puntos de h = 1 a h = 4, frente a +5,9 de
  la media móvil): su tendencia y sus índices estacionales amplifican el ruido al
  proyectarlos.

#### 3.3 Por categoría y por tienda

Fuente: `metricas_por_categoria.csv` y `metricas_por_tienda.csv` (WAPE).

| Categoría | LightGBM | Media móvil | Holt-Winters | Naive est. | Mejora LightGBM |
|---|---|---|---|---|---|
| FOODS | 29,7 % | 34,5 % | 39,3 % | 55,1 % | 13,9 % |
| HOUSEHOLD | 31,7 % | 33,6 % | 40,7 % | 53,9 % | 5,8 % |
| HOBBIES | 35,7 % | 37,1 % | 44,1 % | 59,8 % | 3,8 % |

| Tienda | LightGBM | Media móvil | Holt-Winters | Naive est. | Mejora LightGBM |
|---|---|---|---|---|---|
| CA_1 | 29,0 % | 32,7 % | 38,9 % | 55,6 % | 11,2 % |
| TX_1 | 32,2 % | 36,1 % | 42,1 % | 54,6 % | 10,9 % |
| WI_1 | 31,1 % | 35,0 % | 38,9 % | 54,8 % | 11,2 % |

- **FOODS es donde más gana LightGBM** (13,9 %). Es la categoría con más
  señales externas: días SNAP, eventos y precio. Además es el 68 % de las unidades
  (1,06 M de 1,57 M), así que domina el resultado global.
- En HOBBIES (poca venta y muy irregular) la ventaja es pequeña: hay poca señal que
  aprender más allá del nivel medio.
- Entre tiendas la mejora es casi idéntica (~11 %): el modelo no depende de una
  tienda concreta.

#### 3.4 Por nivel de agregación

Fuente: `metricas_por_nivel.csv` (WAPE semanal de las previsiones sumadas).

| Nivel | LightGBM | Media móvil | Holt-Winters | Naive est. |
|---|---|---|---|---|
| SKU × tienda | 30,6 % | 34,4 % | 40,0 % | 55,1 % |
| Tienda × categoría | 6,3 % | 6,8 % | 7,5 % | 12,3 % |
| Tienda | 4,9 % | 5,1 % | 5,5 % | 8,1 % |
| Total 3 tiendas | 4,2 % | 4,4 % | 4,3 % | 6,8 % |

Al sumar productos, los errores se compensan y el WAPE cae del 30 % al 4-6 %.
Dato interesante: **en el total, Holt-Winters (4,3 %) supera a la media móvil
(4,4 %)**. La estacionalidad existe, pero solo se ve con claridad cuando se agrega
mucho volumen. En cada SKU queda tapada por el ruido.

¿Es mucho un 30 % por SKU? El SKU típico vende unas 10 unidades por semana (mediana
de 10,1 en el año de test, calculada con `previsiones.parquet`). Solo por azar, una
demanda de Poisson de media 10 ya deja un error de alrededor del 15 % aunque se
conozca la media exacta (ver [prevision.md](prevision.md)). Ese es el suelo.

#### 3.5 Por rotación e intermitencia

Calculado con `previsiones.parquet`, agrupando cada serie por su venta media
semanal y su % de semanas sin venta **en el año de test**. Es un análisis a
posteriori, solo para entender el comportamiento; ningún modelo usa esta agrupación.

| Venta media semanal | Series | LightGBM | Media móvil | Holt-Winters | Naive est. |
|---|---|---|---|---|---|
| < 2 uds | 97 | 80,0 % | 84,0 % | 107,1 % | 191,1 % |
| 2-5 | 295 | 53,4 % | 55,4 % | 66,5 % | 102,5 % |
| 5-10 | 353 | 41,4 % | 43,7 % | 50,7 % | 71,3 % |
| 10-25 | 421 | 33,3 % | 36,5 % | 42,3 % | 64,1 % |
| ≥ 25 | 334 | 26,9 % | 31,2 % | 36,0 % | 46,7 % |

| Semanas sin venta | Series | LightGBM | Media móvil | Holt-Winters | Naive est. |
|---|---|---|---|---|---|
| 0 % | 637 | 23,2 % | 25,0 % | 30,3 % | 40,7 % |
| 0-20 % | 559 | 36,0 % | 42,5 % | 47,5 % | 56,3 % |
| 20-50 % | 224 | 51,6 % | 59,5 % | 65,5 % | 102,9 % |
| > 50 % | 80 | 72,8 % | 74,8 % | 96,2 % | 283,2 % |

- En productos de baja rotación el error relativo es alto para todos: con 1 o 2
  unidades por semana, fallar por una unidad ya es un 50-100 %.
- **Holt-Winters y el naive estacional sufren mucho con la intermitencia.** Un
  pico aislado del año pasado se convierte en un índice estacional (o en la
  previsión directa del naive) que se repite este año. Por eso el sesgo de
  Holt-Winters en las series con más de la mitad de semanas a 0 es de +22 %, y el
  del naive de +177 %.
- LightGBM sigue siendo el mejor en todos los grupos, aunque con poca ventaja en
  los extremos (< 2 uds y > 50 % de ceros).

#### 3.6 Calibración de los cuantiles de LightGBM

Fuente: `calibracion_lightgbm.csv` y `calibracion_lightgbm_por_horizonte.csv`
(cobertura = % de semanas con venta real ≤ cuantil).

| Cuantil | Global | h = 1 | h = 2 | h = 3 | h = 4 |
|---|---|---|---|---|---|
| P50 | 52,2 % | 53,9 % | 53,1 % | 51,4 % | 50,6 % |
| P80 | 79,6 % | 80,9 % | 80,0 % | 79,0 % | 78,5 % |
| P90 | 88,9 % | 89,9 % | 88,9 % | 88,6 % | 88,2 % |
| P95 | 93,9 % | 94,6 % | 94,0 % | 93,7 % | 93,4 % |

- Los cuantiles están **bien calibrados**: cada uno cubre lo que promete con
  menos de 1,1 puntos de diferencia en el global.
- Hay una ligera falta de cobertura que crece con el horizonte (el P95 a 4 semanas
  cubre el 93,4 %): cuanto más lejos, más incertidumbre real, y el modelo la
  subestima un poco.
- Por rotación (calculado con `previsiones.parquet`), el P95 cubre entre el 93,3 %
  (productos de ≥ 25 uds/semana) y el 95,4 % (< 2 uds). En los de muy baja rotación
  el P50 cubre el 63 %: muchas semanas se vende 0 y el P50 también es 0, así que la
  semana cuenta como cubierta.
- El **sesgo de −3,5 %** del P50 no es un fallo: con demanda asimétrica (muchas
  semanas normales y algunos picos), la mediana queda por debajo de la media. Es
  lo esperado de un P50, y es una razón más para pedir con cuantiles altos.

---

### 4. Ventajas e inconvenientes

| Criterio | Naive estacional | Media móvil 4 | Holt-Winters | LightGBM |
|---|---|---|---|---|
| Precisión (WAPE SKU) | Muy baja (55,1 %) | Buena (34,4 %) | Media (40,0 %) | **La mejor (30,6 %)** |
| Sesgo | +4,7 %, muy alto en intermitentes | Casi nulo (−0,6 %) | Casi nulo global (+0,8 %), alto en intermitentes | −3,5 % (esperado en un P50) |
| Cómputo | Inmediato | Inmediato | Alto: 1.500 ajustes por origen | Medio: 16 modelos por origen, pero uno para todas las series |
| Mantenimiento | Ninguno | Ninguno | Parámetros por serie; fallos de ajuste a vigilar | Variables y parámetros a revisar; hay que vigilar la deriva de datos |
| Interpretabilidad | Total | Total | Alta (nivel, tendencia, estación) | Media: hace falta importancia de variables o SHAP |
| Cuantiles | No | No (solo con un método aparte) | No en esta versión | **Sí, nativos y calibrados** |
| Baja rotación / intermitencia | Muy malo | Correcto | Malo: sobreajusta picos | El mejor, con poca ventaja |
| Pocos datos | Necesita 1 año exacto | Le bastan 4 semanas | Necesita varios años por serie | Comparte datos entre series; los productos nuevos aprovechan lo aprendido en otros |
| Eventos, SNAP, precio | No | No | No | Sí |

#### Por qué Holt-Winters pierde frente a la media móvil

1. **Demasiados parámetros para tan pocos datos.** Cada serie tiene 52 índices
   estacionales, pero M5 empieza en enero de 2011, así que en el primer origen cada
   semana del año aparece 4 veces como mucho (menos en productos lanzados después).
   Estimar 52 valores con 4 observaciones ruidosas cada uno es **confundir ruido con
   estacionalidad**: una semana con un pico casual se convierte en "temporada alta".
2. **A nivel de SKU el ruido domina.** Con unas 10 unidades por semana, la
   variación aleatoria es mucho mayor que el efecto estacional. La media móvil no
   intenta modelar nada: filtra el ruido y se adapta rápido al nivel actual.
3. **La tendencia proyecta errores.** Aun amortiguada, una racha reciente se
   extrapola, y por eso su error crece más rápido con el horizonte.
4. **La prueba:** al sumar productos y reducir el ruido, Holt-Winters iguala o
   supera a la media móvil (4,3 % frente a 4,4 % en el total). El modelo no está
   mal planteado; está aplicado a un nivel donde la señal estacional es débil.

#### Por qué LightGBM es el campeón

1. **Aprende de todas las series a la vez.** La estacionalidad, el efecto de los
   días SNAP o de Navidad se estiman con 1.500 series, no con 4 años de una sola.
   Eso resuelve el problema que hunde a Holt-Winters.
2. **Combina lo mejor de las referencias.** Tiene la media de 4 semanas como
   variable (así que puede ser, como mínimo, tan bueno como ella) y además el año
   anterior, la volatilidad, el % de ceros, el precio y el calendario.
3. **Usa información que los otros no ven:** eventos y días SNAP de la semana
   objetivo. Por eso gana más en FOODS.
4. **Da cuantiles calibrados**, que es lo que necesita la decisión de pedido. Los
   otros tres modelos solo dan un número.
5. **Gana de forma constante:** 12 de 13 orígenes, 78 % de las series, las 3
   tiendas, las 3 categorías y los 4 horizontes.

---

### 5. De la previsión al pedido

#### Por qué LightGBM para la política

La política de pedido necesita un **cuantil** de la demanda de cada producto, no
una media. LightGBM es el único de los cuatro que lo da de forma nativa, y la
calibración muestra que su P95 se cumple (93,9 % en el backtest semanal). Además
es el más preciso, así que el colchón se apoya en una previsión central mejor.

#### Cómo se usa el P95

Lo detalla [politica_pedido.md](politica_pedido.md). En resumen:

- Cada lunes se pide hasta un **nivel objetivo S**: `pedido = máx(0, S − stock − en tránsito)`.
- S tiene que cubrir **2 semanas** (1 de plazo de entrega + 1 hasta la siguiente
  revisión). Por eso la política no suma los P95 semanales del backtest: **la suma
  de cuantiles no es el cuantil de la suma** (sumar dos P95 da más de un P95 de
  las 2 semanas). La política entrena un **LightGBM cuantílico propio** sobre la
  demanda total de 2 semanas (`src/politica/previsores.py`).
- Ese modelo usa la misma técnica (modelo global, pérdida pinball, variables de
  historia reciente, volatilidad, % de ceros, precio, eventos, SNAP, tienda y
  categoría), pero predice el **residuo** sobre la media móvil × 2. Así no tiene
  que aprender el nivel de cada SKU y la comparación con la regla simple aísla
  solo el efecto del stock de seguridad.
- Su P95 cubre el **94,7 %** de los casos en test, y se elige el P95 porque es el
  menor cuantil que llegó al 95 % de servicio en el año de validación.

**Resultado de negocio** (de [politica_pedido.md](politica_pedido.md) y
`output/politica/`): a igual servicio que la regla simple (96,3 % de servicio de
ciclo, 98,3 % de fill rate), el stock medio baja de 157,2 k$ a **119,2 k$** y el
coste total de 83,2 k$ a **64,7 k$**. Según cómo se iguale el servicio, el ahorro es
del **22-24 % en stock** y del **18-22 % en coste**.

#### Límites honestos del estudio

- **Parámetros de LightGBM fijados a mano**, sin búsqueda de hiperparámetros ni
  parada temprana. Probablemente hay margen de mejora.
- **Holt-Winters con inicialización heurística y sin variantes.** No se ha probado
  un ETS sin estacionalidad, que probablemente quedaría cerca de la media móvil.
- **Sin modelos específicos para demanda intermitente** (Croston, TSB), que son la
  referencia habitual para productos con muchas semanas a 0.
- **Demanda censurada.** M5 registra ventas, no demanda: si hubo roturas, la venta
  real subestima lo que se habría vendido.
- **Cuantiles por separado.** Se corrigen los cruces ordenándolos, pero no hay
  garantía de coherencia entre cuantiles ni entre horizontes.
- **Ligera infracobertura a 3-4 semanas** (P95 al 93,4-93,7 %).
- **Una sola semilla y una sola muestra** de 3 tiendas y 500 SKU de alta facturación.
  Los productos de cola larga estarían menos representados.

#### Qué se probaría después

1. Ajustar los hiperparámetros de LightGBM con orígenes de validación (sin tocar
   el test) y probar el objetivo Tweedie para la previsión central.
2. Añadir Croston/TSB como referencia para series intermitentes.
3. Probar Holt-Winters a nivel de categoría y repartir a SKU (previsión
   jerárquica), donde la estacionalidad sí se ve.
4. Recalibrar los cuantiles con predicción conformal para corregir la
   infracobertura a 3-4 semanas.
5. Explicar el modelo con SHAP para que el responsable de compras vea por qué
   sube o baja la previsión de un producto.

---

### 6. Conclusión

A nivel de producto y semana, el ruido pesa más que la estacionalidad. Por eso un
modelo sencillo como la media móvil de 4 semanas es una referencia difícil de batir,
y un clásico como Holt-Winters, aplicado serie a serie, pierde contra ella.
LightGBM gana porque aprende de las 1.500 series a la vez, usa calendario y precio y,
sobre todo, da **cuantiles calibrados**: reduce el error un 11 % frente a la media
móvil y su P95 se cumple. Ese P95 es lo que permite a la política de pedido ajustar
el colchón al riesgo real de cada producto, y de ahí sale el ahorro de un 22-24 % de
stock al mismo nivel de servicio.

---

## English

This document compares StockSentinel's four forecasting models the way an analyst
would present them to a purchasing manager: what problem is being solved, how each
model works, how it performs over a year it never saw during training, and why one
of them is chosen to drive orders.

It complements [prevision.md](prevision.md) (methodology, in Spanish) and
[politica_pedido.md](politica_pedido.md) (how the forecast is turned into orders,
in Spanish). Unless stated otherwise, figures come from the files in
`output/prevision/`. Some tables (by sales volume and by intermittency) were
computed from `output/prevision/previsiones.parquet`, as noted.

---

### 1. The problem: deciding how much to order, not guessing a number

Every Monday the shop orders each product (SKU) for each store. The order arrives
the following Monday, so stock must last until next week's order arrives. The
business question is not "how much will I sell?" but **"how much do I need on hand
to almost never run out, without filling the warehouse?"**.

A single-number forecast (the mean or the median) does not answer that. If you
order exactly the median, by definition you sell more than that **half of the
weeks**: half of the weeks have stockouts. You also need to know **how far demand
can deviate**, and that varies a lot between products: a stable detergent and a
spiky food item can have the same average sales and very different risk.

That is why the forecast must be **probabilistic**, expressed as **quantiles**:

- **P50** (median): the "central" sales figure. Half of the weeks sell less.
- **P80, P90, P95**: quantities that real demand does not exceed in 80 %, 90 % or
  95 % of weeks.

With the P95 the decision is direct: if I hold stock up to the P95, I only fall
short 1 time in 20. The gap between P95 and P50 is the **safety stock** each
product needs according to its own risk.

**Study data.** M5 (Walmart): 3 stores (CA_1, TX_1, WI_1), 500 SKUs, 1,500 weekly
series. Backtest with **13 origins** every 4 weeks, from 2015-05-24 to 2016-04-24.
At each origin the model only sees the past and forecasts the next 4 weeks. In
total, 52 weeks × 1,500 series = **78,000 forecasts per model**
(`metricas_global.csv`, column `n`).

**Metrics** (error = forecast − actual):

| Metric | What it measures |
|---|---|
| MAE | Units of error per week and series |
| WAPE | Sum of absolute errors / sum of actual sales. Error "as a share of volume"; it does not blow up with zero-sales weeks |
| Bias | Sum of errors / sum of sales. Positive = over-forecast; negative = under-forecast |
| Pq coverage | % of weeks where actual sales were ≤ Pq. A well-calibrated P90 covers ~90 % |

---

### 2. The four models

#### 2.1 Seasonal naive: "same as a year ago"

- **How it works.** The forecast for a week is what was sold in the same week of
  the previous year (52 weeks earlier, same weekday).
- **What it assumes.** That the year repeats itself: annual seasonality dominates
  and the sales level does not change.
- **Implementation** (`src/prevision/modelos.py`, `naive_estacional`). Each target
  week is joined to week t−52 in the known history. Since t−52 is always before the
  origin, there can be no data leakage. If that week is missing, the last known
  week is used.
- **Why it is included.** It is the **minimum baseline**. A model that cannot beat
  it adds nothing.

#### 2.2 4-week moving average: the buyer's rule of thumb

- **How it works.** The forecast is the mean of the last 4 known weeks. The same
  value is used for weeks 1 to 4.
- **What it assumes.** That the near future looks like the recent past. It ignores
  seasonality and events, but averaging filters out weekly noise.
- **Implementation** (`media_movil`). Takes the last 4 rows of each series in the
  history cut at the origin. No parameters to estimate.
- **Why it is included.** It is the **business benchmark**: what a small shop would
  do by hand. It is also the central forecast of the simple rule that the ordering
  policy is compared against. This is the benchmark that really has to be beaten.

#### 2.3 Holt-Winters: the time-series classic

- **How it works.** Exponential smoothing: it keeps three components that are
  updated every week, giving more weight to recent data: a **level** (how much is
  selling now), a **trend** (going up or down) and **52 seasonal indices** (how
  much each week of the year departs from normal).
- **What it assumes.** That the series is well described by those three components
  and that the seasonal pattern is stable from year to year.
- **Implementation** (`holt_winters`, with `statsmodels`):
  - **Additive** version, because there are zero-sales weeks and the multiplicative
    one requires positive values.
  - **Damped trend**, so a recent rise or fall is not projected without limit.
  - The 52 initial indices are estimated by decomposition (heuristic
    initialisation) rather than optimised, because 52 extra parameters per series
    would make fitting slow and unstable. The smoothing parameters are optimised.
  - It is fitted **one series at a time** (1,500 fits per origin, in parallel with
    `joblib`), using only weeks up to the origin.
  - If fitting fails or gives non-finite values, the series falls back to the
    seasonal naive. Negative forecasts are clipped to 0.
- **Why it is included.** It is the **classic seasonal model**: interpretable and
  an industry standard. It tests whether modelling seasonality explicitly helps at
  this level of detail.

#### 2.4 Quantile LightGBM: the machine-learning model

- **How it works.** LightGBM builds many small decision trees, each one correcting
  the errors of the previous ones (*gradient boosting*). It is **a single global
  model** for all 1,500 series, so it learns shared patterns (for example, how food
  reacts to SNAP days, the US food-assistance benefit days) that a single series
  does not have enough data to learn.
- **What it assumes.** That future demand is explained by the recent past, the
  calendar, price and product type, and that this relationship is similar across
  products.
- **Quantiles.** One model is trained per quantile (0.5, 0.8, 0.9 and 0.95) with
  the **pinball loss**. For the P95, falling short costs 0.95 per unit and
  overshooting 0.05: the minimum of that loss is exactly the 95th quantile. Since
  each quantile is trained separately they sometimes cross; P50 ≤ P80 ≤ P90 ≤ P95
  is enforced.
- **Implementation** (`lightgbm` in `modelos.py` and `src/prevision/variables.py`):
  - **Direct strategy:** one model per horizon (h = 1 to 4). For horizon h, every
    feature of target week t is computed with data up to t−h, the last thing known
    at the origin. This avoids data leakage and avoids chaining forecasts (which
    would accumulate errors).
  - **Features:** last 4 known weeks; same week last year and its average with its
    neighbours; 4, 8, 13 and 26-week moving averages; 8-week standard deviation;
    % of zero-sales weeks in the last 13; trend (4-week vs 26-week mean); price at
    the origin and price relative to the last year's median; target-week calendar
    (week of year, month, number of events, state SNAP days, Christmas,
    Thanksgiving, Super Bowl); store, SKU, department and category as categoricals.
  - **No leakage:** the target week's price is **not** used (that would assume
    knowing future promotions). The calendar is, because it is published in advance.
  - **Training at each origin:** expanding window with every week whose sales are
    already known at the origin and that has one year of history (`lag_52`). Fixed
    parameters: 400 trees, learning rate 0.05, 63 leaves, at least 50 rows per leaf,
    80 % row and column subsampling, L2 regularisation = 1, seed 42.
  - That is 4 horizons × 4 quantiles = 16 models per origin.
- **Why it is included.** It is the study's **ML model** and the only one that
  natively produces quantiles, which is what the ordering policy needs.

---

### 3. Results

#### 3.1 Overall result (test year, P50)

Source: `metricas_global.csv`.

| Model | MAE | WAPE | Bias | WAPE vs moving average |
|---|---|---|---|---|
| **LightGBM** | **6.15** | **30.6 %** | −3.5 % | **−11 %** |
| 4-week moving average | 6.92 | 34.4 % | −0.6 % | benchmark |
| Holt-Winters | 8.04 | 40.0 % | +0.8 % | +16 % |
| Seasonal naive | 11.08 | 55.1 % | +4.7 % | +60 % |

LightGBM makes on average 6.2 units of error per week and series, against 6.9 for
the moving average. Holt-Winters is worse than the moving average, and the seasonal
naive is far behind.

**How consistent the result is** (computed from `metricas_por_serie.csv` and
`metricas_por_origen.csv`):

| Comparison | Result |
|---|---|
| LightGBM better than moving average | in **12 of 13 origins** and in **78 %** of the 1,500 series (by MAE) |
| LightGBM better than Holt-Winters | in 94 % of series |
| Holt-Winters better than moving average | in **0 of 13 origins** and in only 17 % of series |

The only origin LightGBM does not win is 2016-02-28 (WAPE 28.7 % vs 28.4 % for the
moving average). It is not the result of a single lucky period.

#### 3.2 By horizon

Source: `metricas_por_horizonte.csv` (WAPE).

| Horizon | LightGBM | Moving avg | Holt-Winters | Seasonal naive | LightGBM gain vs moving avg |
|---|---|---|---|---|---|
| 1 week | 26.5 % | 31.1 % | 34.6 % | 55.8 % | 14.9 % |
| 2 weeks | 30.0 % | 34.2 % | 39.5 % | 55.5 % | 12.1 % |
| 3 weeks | 32.1 % | 35.4 % | 41.6 % | 54.2 % | 9.3 % |
| 4 weeks | 33.7 % | 36.9 % | 44.0 % | 54.8 % | 8.8 % |

- The further ahead, the larger the error, except for the naive (which always looks
  one year back).
- LightGBM's advantage is largest at 1 week, where it makes the most of recent
  information. At 4 weeks the recent past matters less and it gets closer to the
  moving average.
- Holt-Winters degrades faster (+9.4 points from h = 1 to h = 4, vs +5.9 for the
  moving average): its trend and seasonal indices amplify noise when projected.

#### 3.3 By category and by store

Source: `metricas_por_categoria.csv` and `metricas_por_tienda.csv` (WAPE).

| Category | LightGBM | Moving avg | Holt-Winters | Seasonal naive | LightGBM gain |
|---|---|---|---|---|---|
| FOODS | 29.7 % | 34.5 % | 39.3 % | 55.1 % | 13.9 % |
| HOUSEHOLD | 31.7 % | 33.6 % | 40.7 % | 53.9 % | 5.8 % |
| HOBBIES | 35.7 % | 37.1 % | 44.1 % | 59.8 % | 3.8 % |

| Store | LightGBM | Moving avg | Holt-Winters | Seasonal naive | LightGBM gain |
|---|---|---|---|---|---|
| CA_1 | 29.0 % | 32.7 % | 38.9 % | 55.6 % | 11.2 % |
| TX_1 | 32.2 % | 36.1 % | 42.1 % | 54.6 % | 10.9 % |
| WI_1 | 31.1 % | 35.0 % | 38.9 % | 54.8 % | 11.2 % |

- **FOODS is where LightGBM gains most** (13.9 %). It is the category with the most
  external signals: SNAP days, events and price. It is also 68 % of units (1.06 M
  of 1.57 M), so it dominates the overall result.
- In HOBBIES (low, very irregular sales) the advantage is small: there is little
  signal to learn beyond the average level.
- Across stores the gain is almost identical (~11 %): the model does not depend on
  a particular store.

#### 3.4 By aggregation level

Source: `metricas_por_nivel.csv` (weekly WAPE of summed forecasts).

| Level | LightGBM | Moving avg | Holt-Winters | Seasonal naive |
|---|---|---|---|---|
| SKU × store | 30.6 % | 34.4 % | 40.0 % | 55.1 % |
| Store × category | 6.3 % | 6.8 % | 7.5 % | 12.3 % |
| Store | 4.9 % | 5.1 % | 5.5 % | 8.1 % |
| Total, 3 stores | 4.2 % | 4.4 % | 4.3 % | 6.8 % |

When products are added up, errors cancel out and WAPE falls from 30 % to 4-6 %.
An interesting detail: **at the total level, Holt-Winters (4.3 %) beats the moving
average (4.4 %)**. Seasonality exists, but it only shows clearly once a lot of
volume is aggregated. At SKU level it is hidden by noise.

Is 30 % per SKU a lot? The typical SKU sells about 10 units a week (median 10.1 in
the test year, computed from `previsiones.parquet`). Pure chance alone, with a
Poisson demand of mean 10, already leaves an error of around 15 % even if the exact
mean were known (see [prevision.md](prevision.md)). That is the floor.

#### 3.5 By sales volume and intermittency

Computed from `previsiones.parquet`, grouping each series by its average weekly
sales and its % of zero-sales weeks **in the test year**. This is an after-the-fact
analysis, only to understand behaviour; no model uses this grouping.

| Average weekly sales | Series | LightGBM | Moving avg | Holt-Winters | Seasonal naive |
|---|---|---|---|---|---|
| < 2 units | 97 | 80.0 % | 84.0 % | 107.1 % | 191.1 % |
| 2-5 | 295 | 53.4 % | 55.4 % | 66.5 % | 102.5 % |
| 5-10 | 353 | 41.4 % | 43.7 % | 50.7 % | 71.3 % |
| 10-25 | 421 | 33.3 % | 36.5 % | 42.3 % | 64.1 % |
| ≥ 25 | 334 | 26.9 % | 31.2 % | 36.0 % | 46.7 % |

| Zero-sales weeks | Series | LightGBM | Moving avg | Holt-Winters | Seasonal naive |
|---|---|---|---|---|---|
| 0 % | 637 | 23.2 % | 25.0 % | 30.3 % | 40.7 % |
| 0-20 % | 559 | 36.0 % | 42.5 % | 47.5 % | 56.3 % |
| 20-50 % | 224 | 51.6 % | 59.5 % | 65.5 % | 102.9 % |
| > 50 % | 80 | 72.8 % | 74.8 % | 96.2 % | 283.2 % |

- For slow movers the relative error is high for every model: at 1 or 2 units a
  week, missing by one unit is already 50-100 %.
- **Holt-Winters and the seasonal naive suffer badly with intermittency.** An
  isolated spike last year becomes a seasonal index (or the naive's direct
  forecast) that repeats this year. That is why Holt-Winters' bias on series with
  more than half their weeks at zero is +22 %, and the naive's +177 %.
- LightGBM is still the best in every group, though with a small lead at the
  extremes (< 2 units and > 50 % zeros).

#### 3.6 Calibration of LightGBM quantiles

Source: `calibracion_lightgbm.csv` and `calibracion_lightgbm_por_horizonte.csv`
(coverage = % of weeks with actual sales ≤ quantile).

| Quantile | Overall | h = 1 | h = 2 | h = 3 | h = 4 |
|---|---|---|---|---|---|
| P50 | 52.2 % | 53.9 % | 53.1 % | 51.4 % | 50.6 % |
| P80 | 79.6 % | 80.9 % | 80.0 % | 79.0 % | 78.5 % |
| P90 | 88.9 % | 89.9 % | 88.9 % | 88.6 % | 88.2 % |
| P95 | 93.9 % | 94.6 % | 94.0 % | 93.7 % | 93.4 % |

- The quantiles are **well calibrated**: each covers what it promises, within 1.1
  points overall.
- There is slight under-coverage that grows with the horizon (the 4-week P95 covers
  93.4 %): further ahead there is more real uncertainty and the model
  underestimates it a little.
- By sales volume (computed from `previsiones.parquet`), the P95 covers between
  93.3 % (products selling ≥ 25 units/week) and 95.4 % (< 2 units). For very slow
  movers the P50 covers 63 %: many weeks sell 0 and the P50 is also 0, so the week
  counts as covered.
- The P50's **−3.5 % bias** is not a flaw: with skewed demand (many normal weeks and
  a few spikes), the median sits below the mean. That is what a P50 should do, and
  one more reason to order with high quantiles.

---

### 4. Strengths and weaknesses

| Criterion | Seasonal naive | 4-week moving avg | Holt-Winters | LightGBM |
|---|---|---|---|---|
| Accuracy (SKU WAPE) | Very low (55.1 %) | Good (34.4 %) | Medium (40.0 %) | **Best (30.6 %)** |
| Bias | +4.7 %, very high on intermittent items | Almost none (−0.6 %) | Almost none overall (+0.8 %), high on intermittent items | −3.5 % (expected for a P50) |
| Compute | Instant | Instant | High: 1,500 fits per origin | Medium: 16 models per origin, but one for all series |
| Maintenance | None | None | Per-series parameters; fitting failures to watch | Features and parameters to review; data drift to monitor |
| Interpretability | Full | Full | High (level, trend, season) | Medium: needs feature importance or SHAP |
| Quantiles | No | No (only with a separate method) | Not in this version | **Yes, native and calibrated** |
| Slow movers / intermittency | Very poor | Fair | Poor: overfits spikes | Best, by a small margin |
| Little data | Needs exactly 1 year | 4 weeks are enough | Needs several years per series | Shares data across series; new products benefit from what was learned on others |
| Events, SNAP, price | No | No | No | Yes |

#### Why Holt-Winters loses to the moving average

1. **Too many parameters for too little data.** Each series has 52 seasonal
   indices, but M5 starts in January 2011, so at the first origin each week of the
   year appears at most 4 times (fewer for products launched later). Estimating 52
   values from 4 noisy observations each means **mistaking noise for
   seasonality**: a week with a random spike becomes "peak season".
2. **At SKU level, noise dominates.** At about 10 units a week, random variation is
   much larger than the seasonal effect. The moving average does not try to model
   anything: it filters noise and adapts quickly to the current level.
3. **The trend projects errors.** Even damped, a recent streak gets extrapolated,
   which is why its error grows faster with the horizon.
4. **The evidence:** once products are summed and noise shrinks, Holt-Winters
   matches or beats the moving average (4.3 % vs 4.4 % at the total level). The
   model is not badly specified; it is applied at a level where the seasonal
   signal is weak.

#### Why LightGBM is the champion

1. **It learns from all series at once.** Seasonality and the effect of SNAP days
   or Christmas are estimated from 1,500 series, not from 4 years of a single one.
   That solves the problem that sinks Holt-Winters.
2. **It combines the best of the benchmarks.** It has the 4-week mean as a feature
   (so it can be at least as good) plus last year, volatility, % of zeros, price
   and calendar.
3. **It uses information the others cannot see:** events and SNAP days in the
   target week. That is why it gains most in FOODS.
4. **It produces calibrated quantiles**, which is what the ordering decision needs.
   The other three only give one number.
5. **It wins consistently:** 12 of 13 origins, 78 % of series, all 3 stores, all 3
   categories and all 4 horizons.

---

### 5. From forecast to order

#### Why LightGBM for the policy

The ordering policy needs a **quantile** of each product's demand, not an average.
LightGBM is the only one of the four that provides it natively, and calibration
shows its P95 holds (93.9 % in the weekly backtest). It is also the most accurate,
so the buffer rests on a better central forecast.

#### How the P95 is used

[politica_pedido.md](politica_pedido.md) has the details. In short:

- Every Monday the shop orders up to a **target level S**:
  `order = max(0, S − stock − in transit)`.
- S must cover **2 weeks** (1 week of lead time + 1 until the next review). That is
  why the policy does not add up the weekly P95s from the backtest: **the sum of
  quantiles is not the quantile of the sum** (adding two P95s gives more than the
  P95 of the 2 weeks). The policy trains its **own quantile LightGBM** on total
  2-week demand (`src/politica/previsores.py`).
- That model uses the same technique (global model, pinball loss, recent-history,
  volatility, % of zeros, price, events, SNAP, store and category features), but
  predicts the **residual** over the moving average × 2. That way it does not have
  to learn each SKU's level, and the comparison with the simple rule isolates the
  effect of the safety stock alone.
- Its P95 covers **94.7 %** of cases in test, and the P95 is chosen because it is
  the lowest quantile that reached 95 % service in the validation year.

**Business result** (from [politica_pedido.md](politica_pedido.md) and
`output/politica/`): at the same service as the simple rule (96.3 % cycle service,
98.3 % fill rate), average stock falls from $157.2k to **$119.2k** and total cost
from $83.2k to **$64.7k**. Depending on how service is matched, the saving is
**22-24 % in stock** and **18-22 % in cost**.

#### Honest limitations

- **LightGBM parameters set by hand**, with no hyperparameter search or early
  stopping. There is probably room for improvement.
- **Holt-Winters with heuristic initialisation and no variants.** A non-seasonal ETS
  was not tried; it would probably land close to the moving average.
- **No models built for intermittent demand** (Croston, TSB), the usual benchmark
  for products with many zero weeks.
- **Censored demand.** M5 records sales, not demand: when there were stockouts,
  actual sales underestimate what would have been sold.
- **Quantiles trained separately.** Crossings are fixed by sorting, but there is no
  guaranteed consistency across quantiles or horizons.
- **Slight under-coverage at 3-4 weeks** (P95 at 93.4-93.7 %).
- **One seed and one sample** of 3 stores and 500 high-revenue SKUs. Long-tail
  products would be under-represented.

#### What to try next

1. Tune LightGBM hyperparameters on validation origins (without touching the test)
   and try the Tweedie objective for the central forecast.
2. Add Croston/TSB as a benchmark for intermittent series.
3. Try Holt-Winters at category level and split down to SKU (hierarchical
   forecasting), where seasonality does show.
4. Recalibrate quantiles with conformal prediction to fix the 3-4 week
   under-coverage.
5. Explain the model with SHAP so the buyer can see why a product's forecast goes
   up or down.

---

### 6. Conclusion

At product-and-week level, noise outweighs seasonality. That is why a simple model
like the 4-week moving average is a hard benchmark to beat, and a classic like
Holt-Winters, applied series by series, loses to it. LightGBM wins because it learns
from all 1,500 series at once, uses calendar and price, and above all produces
**calibrated quantiles**: it cuts error by 11 % against the moving average and its
P95 holds. That P95 is what lets the ordering policy match the buffer to each
product's real risk, and that is where the 22-24 % stock saving at the same service
level comes from.
