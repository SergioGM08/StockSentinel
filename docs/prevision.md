# Previsión de demanda: metodología y decisiones

Este documento explica cómo se construye y se valida la previsión semanal, y por
qué se ha decidido cada cosa.

## 1. Datos

- **Fuente:** M5 (Walmart), los mismos ficheros que la competición de Kaggle
  *m5-forecasting-accuracy*. `src/datos/descargar_m5.py` los baja de una copia pública
  en GitHub, así que no hace falta tener cuenta de Kaggle.
- **Muestra:** tiendas CA_1, TX_1 y WI_1 (una por estado) y 500 SKU comunes a las tres
  (200 de FOODS, 200 de HOUSEHOLD y 100 de HOBBIES). En total son **1.500 series**.
- **Cómo se eligen los SKU:** son los de más facturación entre el 26 de mayo de 2014 y
  el 24 de mayo de 2015. Esa ventana es **anterior** al backtest: si eligiéramos mirando
  el periodo de test, estaríamos favoreciendo a productos que sabemos que luego venden bien.
- **Vida del producto:** los días anteriores al primer precio publicado se descartan.
  En esos días el artículo no existía en la tienda, así que sus ceros no son demanda nula.
- **Grano:** semanal, de lunes a domingo, solo con semanas completas.
  `semana_inicio` es el lunes.

## 2. Modelos

| Modelo | Idea | Por qué está |
|---|---|---|
| `naive_estacional` | Previsión = ventas de la misma semana del año anterior (t−52) | Es la referencia mínima. Si un modelo no la mejora, no aporta valor. |
| `media_movil_4` | Previsión = media de las últimas 4 semanas conocidas, igual para h = 1 a 4 | Es una referencia más exigente: a nivel de SKU el ruido semanal pesa más que la estacionalidad anual, y promediar lo filtra. |
| `holt_winters` | Suavizado exponencial (ETS) aditivo, con tendencia amortiguada y estacionalidad de 52 semanas, ajustado serie a serie | Es el clásico de series temporales: interpretable, con nivel, tendencia y estacionalidad explícitos. |
| `lightgbm` | Un único modelo de *gradient boosting* para las 1.500 series, con regresión cuantílica | Aprende patrones compartidos entre productos y tiendas, y usa variables externas (eventos, SNAP, precio). |

**Holt-Winters, detalles**
- Se usa la versión aditiva porque hay semanas con 0 ventas, y la multiplicativa
  exige valores positivos.
- La tendencia es amortiguada (φ < 1), para no proyectar sin límite una subida o
  una bajada reciente.
- Los 52 índices estacionales iniciales se estiman por descomposición
  (inicialización heurística) en lugar de optimizarlos. Optimizar 52 parámetros más
  por serie hace el ajuste lento e inestable.
- Si el ajuste falla, la serie cae al naive estacional.

**LightGBM, detalles**
- Usa una **estrategia directa**: un modelo por horizonte (h = 1 a 4). En el modelo
  de horizonte h, todas las variables de la semana objetivo t se calculan con datos
  hasta t−h, que es lo último que se conoce en el origen. Así no hay fuga de datos y no
  hace falta predecir de forma recursiva, que acumula errores.
- **Variables:**
  - Últimas 4 semanas conocidas y la misma semana del año anterior.
  - Medias móviles de 4, 8, 13 y 26 semanas, desviación típica, porcentaje de semanas
    sin venta y una señal de tendencia (media de 4 semanas frente a media de 26).
  - Precio en el origen y precio relativo frente a la mediana del último año. No se usa
    el precio de la semana objetivo, para no suponer que se conocen las promociones futuras.
  - Calendario de la semana objetivo: semana del año, mes, número de eventos, días SNAP
    del estado, Navidad, Acción de Gracias y Super Bowl. El calendario se publica con
    antelación, así que es legítimo usarlo.
  - Identificadores de tienda, SKU, departamento y categoría como variables categóricas.
- **Cuantiles:** se entrena un modelo por cuantil (0,5, 0,8, 0,9 y 0,95) con pérdida
  *pinball*. El P50 es la previsión puntual: minimiza el error absoluto, que es lo que
  mide el WAPE. Como cada cuantil se entrena por separado, a veces se cruzan; por eso
  se fuerza p50 ≤ p80 ≤ p90 ≤ p95.
- El naive y Holt-Winters solo dan el P50 en esta versión; sus columnas de cuantil van
  vacías. La política de pedido no usa estas previsiones: entrena su propio modelo
  cuantílico sobre la demanda de 2 semanas (plazo + revisión). Ver docs/politica_pedido.md.

## 3. Validación: backtest con origen rodante

1. **Origen:** un domingo que hace de "hoy". El modelo solo ve las semanas hasta ese día.
2. Prevé las 4 semanas siguientes y se compara con lo que se vendió de verdad.
3. Se avanza 4 semanas y se repite. Son **13 orígenes**, del 24 de mayo de 2015 al
   24 de abril de 2016, que cubren 52 semanas. Así cada semana del año de test (con
   Navidad, Acción de Gracias y Super Bowl incluidas) se prevé exactamente una vez.
4. En cada origen se vuelve a entrenar con todo lo conocido hasta ese día (ventana creciente).
5. Además, desde el último domingo con datos (22 de mayo de 2016) se genera la previsión
   **a futuro** (`tipo = futuro`) de las 4 semanas siguientes, sin valor real.

Un reparto aleatorio entre entrenamiento y test haría trampa: el modelo aprendería con
semanas posteriores a las que tiene que prever.

## 4. Métricas

El error se define como previsión − real.

| Métrica | Fórmula | Lectura |
|---|---|---|
| MAE | media de \|error\| | Unidades de error por semana y serie |
| WAPE | Σ\|error\| / Σ real | Error total en proporción al volumen. A diferencia del MAPE, no explota con semanas de 0 ventas. |
| Sesgo | Σ error / Σ real | Positivo: prevé de más (sobrestock). Negativo: prevé de menos (roturas). |
| Cobertura Pq | % de semanas con real ≤ Pq | Un P90 bien calibrado cubre alrededor del 90 % |
| Pinball | pérdida cuantílica media | Para comparar cuantiles entre modelos |

**Ejemplo.** Un SKU vende 10, 0 y 20 unidades y la previsión es 12, 2 y 14:
- Los errores son +2, +2 y −6.
- MAE = 10/3 = 3,3.
- WAPE = 10/30 = 33 %.
- Sesgo = −2/30 = −6,7 % (el modelo se queda corto).

## 5. Resultados del backtest (v1)

Son 52 semanas × 1.500 series = 78.000 previsiones por modelo. Todas las métricas se
calculan sobre el P50.

| Modelo | MAE | WAPE | Sesgo |
|---|---|---|---|
| lightgbm | 6,16 | **30,6 %** | −3,5 % |
| media_movil_4 | 6,92 | 34,4 % | −0,6 % |
| holt_winters | 8,04 | 40,0 % | +0,8 % |
| naive_estacional | 11,08 | 55,1 % | +4,7 % |

**WAPE por horizonte**

| Horizonte | lightgbm | media_movil_4 | holt_winters | naive_estacional |
|---|---|---|---|---|
| 1 semana | 26,5 % | 31,1 % | 34,6 % | 55,8 % |
| 2 semanas | 30,0 % | 34,2 % | 39,5 % | 55,5 % |
| 3 semanas | 32,1 % | 35,4 % | 41,6 % | 54,2 % |
| 4 semanas | 33,7 % | 36,9 % | 44,0 % | 54,8 % |

### Lectura

- **LightGBM es el campeón.** Frente a la mejor referencia simple, la media móvil de
  4 semanas, reduce el WAPE un **11 %** (de 34,4 % a 30,6 %). Gana en 12 de los 13
  orígenes y en el 78 % de las series. Frente al naive estacional, la mejora llega
  al 45 %, pero esa referencia es débil a este nivel de detalle.
- **Holt-Winters pierde contra la media móvil.** Con solo 2 a 4 años de datos ruidosos
  por serie, estimar 52 índices estacionales sobreajusta: confunde ruido con
  estacionalidad. Un modelo más sencillo funciona mejor. Es un resultado honesto y útil
  para defender en una entrevista.
- **Sesgo de LightGBM (−3,5 %).** Es lo esperable de un P50 cuando la demanda es
  asimétrica, porque la mediana queda por debajo de la media. Por eso la política de
  pedido usa cuantiles altos y no el P50.
- **Calibración de los cuantiles de LightGBM:**

  | Cuantil | Cobertura obtenida |
  |---|---|
  | P50 | 52 % |
  | P80 | 80 % |
  | P90 | 89 % |
  | P95 | 94 % |

  Están bien calibrados.

### ¿Es mucho un 30 % de error?

El 30 % es el error al nivel más fino: cada SKU, en cada tienda y en cada semana. Al
sumar series, los errores se compensan y el WAPE cae mucho:

| Nivel de agregación (semanal) | lightgbm | media_movil_4 | holt_winters | naive_estacional |
|---|---|---|---|---|
| SKU × tienda | 30,6 % | 34,4 % | 40,0 % | 55,1 % |
| Tienda × categoría | 6,3 % | 6,8 % | 7,5 % | 12,3 % |
| Tienda | 4,9 % | 5,1 % | 5,5 % | 8,1 % |
| Total (3 tiendas) | 4,2 % | 4,4 % | 4,3 % | 6,8 % |

Además, el SKU típico vende unas 10 unidades por semana. Aunque se conociera su demanda
media exacta, la aleatoriedad de las compras deja un error de alrededor del **15 %**: es
el error de la mediana con una distribución de Poisson de media 10. La demanda real es
más irregular todavía, así que ese 15 % es un suelo que ningún modelo puede bajar.

El error que importa es el del nivel al que se toma la decisión. Aquí se pide por SKU,
y por eso la política cubre la incertidumbre con cuantiles altos en lugar de fiarse
del P50.

## 6. Salidas (`output/prevision/`)

- `previsiones.parquet`: una fila por semana objetivo, tienda, SKU, modelo y origen.
  Columnas: `semana_inicio, tienda_id, sku_id, modelo, fecha_origen, horizonte_semanas,
  tipo, fold, prev_p50, prev_p80, prev_p90, prev_p95, unidades_reales`. `fold` vale 0 en
  las filas futuras y `unidades_reales` es nulo en ellas.
- `metricas_*.csv`: errores globales, por horizonte, por categoría, por tienda, por
  origen, por serie y por nivel de agregación (`metricas_por_nivel.csv`).
- `calibracion_lightgbm*.csv`: cobertura y pinball de los cuantiles.

`src/exportar` traduce las claves naturales a las claves enteras del modelo de Power BI.
