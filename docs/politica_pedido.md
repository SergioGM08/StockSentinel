# Política de pedido basada en cuantiles

Fase 4 de StockSentinel. Decide **cuánto pedir cada lunes** para cada SKU y tienda,
y mide en una simulación cuánto servicio, roturas y stock inmovilizado produce cada
forma de decidirlo.

Código: `src/politica/`. Ejecución desde la raíz del repositorio:

```bash
python -m src.politica.ejecutar   # entrena, simula y exporta (≈1-2 min)
python -m src.politica.graficos   # genera docs/img/politica_*.png
```

Para regenerarlo todo y comprobar las cifras de control, usa la skill de Claude Code
`regenerar-y-validar`. Historial de correcciones: [cambios.md](cambios.md).

Lee los Parquet de `data/procesado/`. Dependencias: `numpy`, `pandas`, `scipy`, `lightgbm`, `pyarrow` y `matplotlib`.

---

## 1. La idea en una frase

No se pide "lo que se espera vender", sino **lo que hace falta para no quedarse sin
stock en el 95 % de los casos**. Ese "95 % de los casos" es un **cuantil** de la
demanda, y es lo que este módulo calcula y pone a prueba.

## 2. Cómo funciona la política: revisión periódica (R, S)

Cada lunes se mira el stock y se pide lo que falta para llegar a un **nivel
objetivo S**:

```
cantidad a pedir = máx(0, S − stock disponible − pedidos en tránsito)
```

**¿Qué tiene que cubrir S?** El pedido de hoy llega el lunes que viene (plazo de
1 semana). El siguiente pedido se hace el lunes que viene y llega dentro de 2
semanas. Así que el stock de hoy más lo que pida hoy tiene que aguantar
**2 semanas** de ventas: el plazo más el periodo de revisión.

```
lunes 1: pido ──────────► lunes 2: llega lo pedido; pido otra vez ──► lunes 3: llega
         |◄─────────── S tiene que cubrir estas 2 semanas ──────────►|
```

S se descompone en dos partes:

```
S = demanda prevista para 2 semanas (P50) + stock de seguridad
```

Todas las políticas que se comparan son iguales en todo lo demás. **Solo cambian
en cómo calculan el stock de seguridad**, que es justo la decisión que importa.

### Por qué esta política y no otra

| Alternativa | Por qué no es la principal |
|---|---|
| **(R, S) revisión periódica** ✅ | Encaja con un comercio que pide una vez por semana. Se explica con una fórmula y una sola cifra (S) por SKU. |
| (s, Q) punto de pedido y cantidad fija | Necesita vigilar el stock a diario y pedir cualquier día. No encaja con el pedido de los lunes. |
| (s, S) mín./máx. | Ahorra pedidos pequeños si cada pedido tiene un coste fijo. En M5 no hay ese dato, así que el mínimo no aporta nada. |
| Optimización estocástica / RL | Es más potente pero no se explica en una entrevista, y el beneficio frente a (R, S) es pequeño con un plazo fijo. |

## 3. Explicación de la previsión cuantílica (la parte 2 del plan)

### 3.1 Qué es un cuantil, con un ejemplo

Supón que un SKU ha vendido estas cantidades en 2 semanas, en 20 ocasiones
distintas, ordenadas de menor a mayor:

```
18 20 22 23 24 25 25 26 27 28 28 29 30 31 32 33 35 38 41 52
```

* El **P50 (mediana)** está en el centro: ~28. La mitad de las veces se vende menos y
  la otra mitad, más. Si tienes 28 unidades, **te quedas sin stock la mitad de las
  veces**.
* El **P95** deja por debajo el 95 % de los casos: ~41. Si tienes 41 unidades,
  solo te quedas sin stock 1 de cada 20 veces.

La diferencia, 41 − 28 = 13 unidades, es el **stock de seguridad**: lo que guardas
de más para cubrir los periodos buenos.

> Pedir con la **media** equivale a aceptar roturas en casi la mitad de las semanas.
> Por eso la política trabaja con cuantiles y no con medias.

### 3.2 Tres maneras de estimar el P95

Las tres parten de la misma previsión central (media de las últimas 4 semanas × 2)
y añaden un stock de seguridad calculado de forma distinta.

**a) Normal (la de los manuales).**
`S = previsión + z × σ`, donde σ es la desviación típica del error histórico y
z = 1,645 para el 95 %. Supone que el error sigue una campana de Gauss. Falla con
la demanda intermitente (muchas semanas a 0 y algún pico), porque la cola real es
más larga que la de la normal.

**b) Cuantil de residuos (empírico).**
Se guardan los errores (venta real − previsión) de las últimas 104 semanas y se coge
directamente su percentil 95. No supone ninguna distribución.
*Ejemplo:* si la venta superó a la previsión en más de 9 unidades solo en el 5 % de
las semanas, el stock de seguridad es 9.

**c) Regresión cuantílica con LightGBM (la elegida).**
Un modelo aprende el P95 a partir de variables que **cambian semana a semana**:
volatilidad reciente, % de semanas a cero, precio y cambios de precio, eventos y
días SNAP de las 2 semanas siguientes, categoría y tienda. Se entrena con la
**pérdida pinball**:

```
si me quedo corto en u unidades → penalización = 0,95 × u
si me paso en u unidades        → penalización = 0,05 × u
```

Quedarse corto cuesta 19 veces más que pasarse, así que el modelo aprende a
quedarse por encima en el 95 % de los casos. El mínimo matemático de esta pérdida
es justo el cuantil 95. El modelo predice el **residuo** sobre la media móvil, no la
demanda entera, para no tener que aprender el nivel de cada SKU.

### 3.3 Ejemplo real: dos SKU en CA_1, pedido del lunes 23-05-2016

| | HOUSEHOLD_1_498 (estable) | FOODS_2_293 (errático) |
|---|---|---|
| Ventas de las últimas 8 semanas | 12 19 19 17 9 16 14 16 | **75 78** 21 20 14 11 11 9 |
| Previsión central 2 semanas (P50) | 31 | 26 |
| Stock de seguridad P95 (LightGBM) | **10** (+32 %) | **70** (+267 %) |
| Stock de seguridad de la regla simple | 22 (+80 %) | 18 (+80 %) |

La regla simple aplica a todos el mismo porcentaje. **Sobra stock en el SKU
estable y falta en el errático.** La regresión cuantílica ajusta el colchón al
riesgo real de cada SKU, y de ahí sale el ahorro.

### 3.4 ¿Se cumple de verdad el 95 %? (calibración)

Si el P95 está bien calibrado, la demanda real debe quedar por debajo del P95 en el
95 % de los casos. Medido en el año de test (mayo 2015 – mayo 2016):

| Cuantil pedido | Normal | Cuantil de residuos | LightGBM |
|---|---|---|---|
| 0,80 | 0,828 | 0,806 | **0,802** |
| 0,90 | 0,906 | 0,898 | **0,898** |
| 0,95 | 0,945 | 0,942 | **0,947** |
| 0,99 | 0,980 | 0,979 | **0,986** |

LightGBM es el mejor calibrado. La normal se pasa en los cuantiles bajos y se queda
corta en los altos, que es lo que se espera con colas largas.

## 4. Supuestos (acordados; editables en `src/supuestos.py`)

Los supuestos de negocio están definidos **en un solo sitio**, `src/supuestos.py`,
que usan tanto la simulación como la exportación a Power BI. Los parámetros propios
de la simulación (periodos, rejillas, objetivo de servicio) están en
`src/politica/config.py`.

| Supuesto | Valor | Motivo |
|---|---|---|
| Plazo de entrega | 1 semana | M5 no trae proveedores |
| Revisión | cada lunes | comercio pequeño que pide semanalmente |
| Coste de compra | 60 % del **precio de referencia** del SKU | M5 no trae costes |
| Precio de referencia | media del precio **hasta el 25-05-2014** (antes del primer lunes simulado) | sin fuga de datos: el coste de 2014 no puede depender de precios de 2016 |
| Coste de mantener stock | 25 % anual del coste, sobre el **stock medio de la semana** | capital, espacio y merma |
| Venta perdida | margen = 40 % del precio | el cliente no espera: la venta se pierde |
| Stock inicial | 2 semanas de demanda media | arranque neutro |
| Demanda | ventas de M5 | M5 no registra roturas: las ventas son una cota inferior de la demanda |

Las cifras están en **$** (la moneda de M5).

### 4.1 Cómo se miden los KPI

| KPI | Definición | Ejemplo |
|---|---|---|
| **Servicio de ciclo** | % de semanas **con demanda** (y con el SKU ya a la venta) en las que no se pierde ninguna unidad | Un SKU vende en 40 de 52 semanas y rompe en 2: servicio = 38 / 40 = 95 %. Las 12 semanas sin ventas no cuentan, porque en ellas es imposible romper |
| **Fill rate** | unidades servidas / unidades demandadas | Se piden 1.000 y se sirven 980: 98 % |
| **Stock medio** | media semanal del valor a coste del stock **medio** de cada semana | ver abajo |
| **Coste de mantenimiento** | Σ stock medio × coste unitario × 25 % / 52 | |
| **Margen perdido** | Σ unidades perdidas × (precio − coste) | |
| **Coste total** | mantenimiento + margen perdido | es el KPI para comparar políticas |

**Stock medio de la semana.** El lunes hay *A* unidades y durante la semana se
venden *d* a ritmo constante:

* Sin rotura (*d* ≤ *A*): el stock baja en línea recta de *A* a *A − d*; la media es
  *A − d/2*. *Ejemplo:* hay 10 y se venden 4 → baja de 10 a 6, media **8**. Con el
  stock del domingo se contarían 6, un 25 % menos de lo que de verdad ocupa almacén.
* Con rotura (*d* > *A*): el stock se agota en la fracción *A/d* de la semana. La
  media es el área del triángulo: *A² / (2d)*. *Ejemplo:* hay 4 y se piden 8 → se
  agota a mitad de semana, media **1**.

## 5. Validación sin fuga de datos

```
2011 ───────── entrenamiento ───────── │ validación (may-14 → may-15) │ test (may-15 → may-16)
```

* **Validación**: solo se usa para **elegir parámetros**: el colchón o cuantil con
  el que **cada familia** llega al 95 % de servicio y el cuantil de mínimo coste.
* **Test**: se evalúa una sola vez con esos parámetros congelados. Coincide con los
  13 orígenes del backtest de previsión.
* LightGBM se entrena dos veces: con datos hasta la validación y con datos hasta el
  test. El horizonte de cada fila de entrenamiento acaba antes del periodo simulado.
* El precio de referencia (y por tanto el coste unitario) solo usa semanas
  anteriores al primer lunes de validación.

## 6. Resultados (año de test, 1.500 series)

![Frontera servicio-stock](img/politica_frontera.png)

### 6.1 Comparación a igual servicio

Comparar el stock de dos políticas solo es justo si dan **el mismo servicio**: con
más stock siempre se rompe menos. Se hace de dos formas (código en
`src/politica/comparacion.py`, resultado en `output/politica/comparacion_igual_servicio.csv`):

**a) Calibrada en validación (lo que haría un comercio).** Cada familia usa el
menor colchón o cuantil que llegó al 95 % en el año de validación, y se aplica tal
cual en el test.

| Política (parámetro elegido en validación) | Servicio test | Fill rate | Stock medio | Coste anual total |
|---|---|---|---|---|
| Regla simple (media 4 sem + 80 %) | 96,3 % | 97,9 % | 157,2 k$ | 83,2 k$ |
| Normal (P94) | 96,0 % | 98,2 % | 128,7 k$ (−18 %) | 70,9 k$ (−15 %) |
| Cuantil de residuos (P94) | 95,6 % | 98,0 % | 127,1 k$ (−19 %) | 74,4 k$ (−11 %) |
| **LightGBM (P95)** | **96,3 %** | **98,3 %** | **119,2 k$ (−24 %)** | **64,7 k$ (−22 %)** |

LightGBM y la regla simple acaban con **el mismo servicio en test (96,3 %)**, así
que aquí la comparación es directa: **un 24 % menos de stock y un 22 % menos de coste**.

**b) Interpolada al 95 % exacto en test.** Con la curva servicio-stock de cada
familia se interpola el stock que da justo un 95 %. No es operable (mira el test),
pero elimina que una familia se pase más que otra del objetivo.
*Ejemplo de interpolación:* si con un colchón del 70 % el servicio es 95,4 % y con
el 60 % es 93,9 %, el 95 % queda a 3/4 del camino entre los dos stocks.

| Política | Stock medio al 95 % | Coste total al 95 % |
|---|---|---|
| Regla simple | 140,3 k$ | 90,5 k$ |
| Normal | 121,5 k$ (−13 %) | 77,6 k$ (−14 %) |
| Cuantil de residuos | 123,0 k$ (−12 %) | 78,6 k$ (−13 %) |
| **LightGBM** | **109,8 k$ (−22 %)** | **74,1 k$ (−18 %)** |

**Conclusión:** las dos formas coinciden. A igual servicio, LightGBM necesita
**entre un 22 % y un 24 % menos de stock** que la regla simple y cuesta **entre un
18 % y un 22 % menos**. La versión anterior de este documento decía −30 % de stock
y −24 % de coste: esa cifra estaba inflada por cómo se medía el stock (ver
[cambios.md](cambios.md)).

* La regla simple necesita un colchón del **80 %** para llegar al 95 %. Lo hace
  porque protege igual a todos los SKU.
* La normal y el cuantil de residuos quedan casi empatados. Con la misma previsión
  central, cambiar la fórmula del colchón aporta poco. Lo que más ahorra es que el
  colchón dependa del contexto (LightGBM): un **11 %** menos de stock que los
  residuos al 95 % exacto.

![Costes por política](img/politica_costes.png)

### 6.2 Las 6 políticas de Power BI

| Política | Servicio de ciclo | Fill rate | Stock medio | Coste total |
|---|---|---|---|---|
| P50 | 66,2 % | 86,2 % | 54,4 k$ | 324,7 k$ |
| P80 | 86,5 % | 94,5 % | 81,6 k$ | 139,8 k$ |
| P90 | 93,0 % | 97,0 % | 100,3 k$ | 88,7 k$ |
| **Servicio 95 %** (LightGBM P95, calibrado) | **96,3 %** | **98,3 %** | **119,2 k$** | **64,7 k$** |
| Mínimo coste | 99,1 % | 99,5 % | 170,7 k$ | 52,3 k$ |
| Regla simple (+80 %, calibrada) | 96,3 % | 97,9 % | 157,2 k$ | 83,2 k$ |

Las políticas 2 y 3 se llamaban "Servicio 80 %" y "Servicio 90 %", pero son
cuantiles fijos de la demanda de 2 semanas y no dan ese servicio (dan 86,5 % y
93,0 %). Ahora se llaman P80 y P90. "Servicio 95 %" sí está calibrada: es el menor
cuantil de LightGBM que llegó al 95 % en validación (sale el P95).

### 6.3 95 % frente a mínimo coste

Con estos costes, quedarse sin una unidad cuesta el 40 % del precio y guardarla una
semana cuesta 0,6 × 25 % / 52 ≈ 0,29 % del precio. La fórmula del vendedor de
periódicos da el cuantil óptimo:

```
cuantil óptimo = Cu / (Cu + Co) = 0,40 / (0,40 + 0,0029) ≈ 0,993
```

La validación lo confirma: P99 en FOODS y HOBBIES y P99,5 en HOUSEHOLD.

| | Servicio 95 % | Mínimo coste |
|---|---|---|
| Servicio de ciclo | 96,3 % | 99,1 % |
| Stock medio | 119,2 k$ | 170,7 k$ (+43 %) |
| Coste total | 64,7 k$ | 52,3 k$ (−19 %) |

**Lectura de negocio:** con un margen del 40 %, compensa tener mucho stock. El 95 %
cuesta unos 12 k$ más al año, pero libera 51 k$ de caja. Para un comercio
pequeño con poca tesorería, el 95 % puede ser razonable aunque no sea el óptimo
contable. Es una decisión de negocio, no del modelo, y el informe la muestra
lado a lado.

## 7. Salidas

En `output/politica/` (las recoge `src/exportar` para `output/powerbi/`):

| Fichero | Contenido |
|---|---|
| `dim_politica.parquet` | 6 políticas: P50, P80, P90, Servicio 95 % (objetivo, calibrada), mínimo coste y regla simple (calibrada) |
| `fact_simulacion_stock.parquet` | semana × SKU × tienda × política: stock inicial, recepción, demanda, servidas, perdidas, stock final, **stock medio**, pedido y **lanzado** (SKU ya a la venta) |
| `fact_pedido.parquet` | lunes × SKU × tienda × política, con `tipo` = backtest o futuro (el próximo lunes, 23-05-2016) |
| `barrido_politicas.csv` | KPI de todas las familias y parámetros, por categoría, en validación y test |
| `comparacion_igual_servicio.csv` | comparación a igual servicio (calibrada en validación e interpolada en test) |
| `cobertura_cuantiles.csv` | calibración de cada método |
| `resumen_politicas_test.csv` | KPI de las 6 políticas exportadas |

Las claves de producto y tienda se dejan como `sku_id` y `tienda_id`. El paso de
exportación común las traduce a `producto_key` y `tienda_key`.

## 8. Limitaciones

* **Demanda censurada.** Si Walmart tuvo roturas, las ventas subestiman la demanda
  y la simulación es algo optimista.
* **Plazo fijo.** Con un plazo variable, el horizonte tendría que incluir esa
  incertidumbre y el stock de seguridad saldría mayor.
* **Sin restricciones** de lote mínimo, espacio en lineal ni caducidad. En
  alimentación fresca, la merma limitaría el cuantil de mínimo coste.
* **Granularidad semanal.** Dentro de la semana no se modela en qué día ocurre la
  rotura. El servicio de ciclo cuenta las semanas con alguna unidad perdida, y el
  stock medio supone que la demanda llega repartida por igual durante la semana.
* **Calibración con rejilla.** Cada familia se calibra al menor valor de su
  rejilla que llega al 95 %, así que en test unas se pasan un poco más que otras.
  Por eso se da también la comparación interpolada.

## 9. Preguntas típicas de entrevista

* **¿Por qué cuantiles y no media + colchón?** Porque el colchón óptimo depende de
  la incertidumbre de cada SKU, no de su nivel. El cuantil la mide directamente.
* **¿Por qué la pérdida pinball?** Porque su mínimo es el cuantil, igual que el
  mínimo del error cuadrático es la media.
* **¿Cómo sabes que el P95 es un P95?** Por la cobertura en test: 94,7 %.
* **¿Por qué no cuentas las semanas sin ventas en el servicio?** Porque en ellas es
  imposible romper: con muchos SKU de poca rotación, contarlas inflaría el servicio
  sin que la política haga nada.
* **¿Cómo comparas dos políticas de forma justa?** A igual servicio: calibrando cada
  una al mismo objetivo en validación y, como comprobación, interpolando su curva
  servicio-stock en test.
* **¿Por qué no elegiste el cuantil mirando el test?** Habría fuga de datos. Se
  elige en validación y se informa en test. Por la misma razón, el coste unitario
  usa solo precios anteriores al periodo simulado.
