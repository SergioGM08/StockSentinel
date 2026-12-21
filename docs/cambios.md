# Registro de cambios

Cada entrada explica qué se cambió, por qué y cómo cambian las cifras. Las cifras
son del año de test (25-05-2015 → 16-05-2016, 1.500 series) salvo que se diga otra
cosa.

---

## 2026-12-22 · Licencia PolyForm Noncommercial

El repositorio era público pero no tenía licencia. Se añade `LICENSE.md` con
PolyForm Noncommercial 1.0.0 y un apartado en el README: se puede ver, probar y
modificar sin fines comerciales, y el uso comercial necesita una licencia aparte del
autor. Se descartan MIT (cualquiera podría venderlo) y AGPL-3.0 (una empresa podría
usarlo internamente sin pagar). No cambia ninguna cifra.

---

## 2026-12-17 · Página de detalle oculta y documentación final

### Resumen

Últimos retoques antes de publicar el repositorio. No cambia ningún dato ni
ninguna cifra de control.

- **Dos páginas de detalle.** La página de drill-through visible se quedaba con el
  último producto abierto desde la tabla aunque luego se entrara por la pestaña. Ahora
  hay una página **Detalle por SKU urgentes**, oculta, a la que solo se llega con
  Obtener detalles desde la tabla de la página 1 (y se vuelve con Atrás), y una página
  **Detalle por SKU** visible, sin drill-through, que se filtra con los segmentadores.
- **Segmentadores sincronizados** (Tienda, Categoría, SKU) en todas las páginas salvo
  en la de urgentes. En Detalle por SKU se pueden elegir varios productos: el título
  lo dice ("N productos en…") y la leyenda avisa de que la línea P95 solo aparece con
  un producto.
- **Documentación.** El README y la sección 5 de `PowerBI/guia_modelo_powerbi.md`
  describían un diseño antiguo de 5 páginas; ahora describen el informe real. Se
  quitan los enlaces a borradores privados y se añade cómo abrir el `.pbip` en otro
  equipo (parámetro `RutaPowerBI`).
- **`.gitignore`**: se excluye `.claude/worktrees/` (copias de trabajo temporales).
- **Comparación de modelos en el README**: apartado con la idea y la matemática de
  los 4 modelos y sus resultados, y gráfico nuevo `docs/img/prevision_modelos.png`
  (`python -m src.prevision.graficos`, a partir de los CSV de `output/prevision/`).
- **Filtros y nombres.** Se quitan los filtros de página vacíos y el informe se abre
  en el Resumen ejecutivo. En Previsión y precisión el gráfico "WAPE por antelación"
  lleva su propio filtro `es_campeon = True`, porque la página no fija el modelo y sin
  él mezclaba los 4 (ahora 26,5 % a 1 semana → 33,7 % a 4), y las barras usan la nueva
  columna calculada `dim_modelo[Nombre modelo]` (LightGBM, Media móvil 4 sem.,
  Holt-Winters, Naive estacional). En Política de pedido y stock las barras y la
  matriz usan `etiqueta` y la matriz ya no tiene fila de total, que sumaba políticas
  que no se pueden sumar.
- **Estudio y explicación del informe.** Nuevos `docs/estudio_modelos.md` (cómo
  funciona cada modelo, resultados por horizonte, categoría, nivel y rotación, y
  ventajas e inconvenientes) y `docs/informe_powerbi.md` (qué hace cada visual y qué
  historia cuenta), en español e inglés. Se borra `PowerBI/pasos_arreglo_filtros.md`
  (pasos ya aplicados) y `CLAUDE.md` nombra la media móvil de 4 semanas como cuarto
  modelo.

---

## 2026-12-15 · Lectura de la P95, títulos de tarjetas y proyecto .pbip

### Resumen

Tres retoques para que el informe se lea sin abrir el panel de filtros y para
versionarlo en GitHub. No cambia ningún dato ni ninguna cifra de control.

- **P95 en la página 4.** La línea P95 sumaba el P95 de cada SKU y, con todos los
  productos, salía muy por encima del P50 (unos 50 k frente a 30 k). Sumar
  cuantiles no da el cuantil del total, así que esa cifra no es "la previsión
  prudente de la tienda". Nueva medida `Previsión P95 (un SKU)` (carpeta 2
  Precisión): `IF ( HASONEVALUE ( dim_producto[sku_id] ), [Previsión P95] )`. El
  gráfico usa esta medida, así que la línea P95 solo aparece al elegir un producto
  (por drill-through o con el segmentador). En la tabla de las próximas 4 semanas
  se mantiene la suma, pero la columna se titula "P95 suma SKU".
- **Títulos de tarjetas.** El nombre del campo en el visual dice qué filtro lleva:
  "Productos urgentes (tienda-SKU)" en la página 1, y "Ahorro vs regla simple ($)
  (política calibrada)" y "Nivel de servicio de ciclo (política calibrada)" en la
  página 3.
- **Proyecto .pbip.** El informe se guarda también como proyecto de Power BI
  (`PowerBI/StockSentinel.pbip`, con `StockSentinel.Report/` y
  `StockSentinel.SemanticModel/`). Son ficheros de texto (JSON y TMDL), así que
  los cambios de medidas y visuales se ven en GitHub. No se suben la caché con los
  datos importados (`.pbi/cache.abf`, unos 30 MB) ni la configuración local
  (`.pbi/localSettings.json`): al abrir el .pbip, Power BI vuelve a cargar los
  Parquet de la ruta del parámetro `RutaPowerBI`, que hay que cambiar si el
  proyecto está en otra carpeta. El `.pbix` sigue fuera del repositorio.

---

## 2026-12-15 · Filtros del informe de Power BI

### Resumen

En la revisión del informe se vio que los filtros de página estaban puestos pero
**sin ningún valor marcado**, así que las tarjetas sumaban las 6 políticas y los 4
modelos. No cambia ningún dato ni ninguna medida: solo cómo se filtran las páginas.
Se ha actualizado la guía de vistas (`PowerBI/guia_vistas_powerbi.html`) con la
configuración correcta y se han añadido las cifras de control del informe a
`PowerBI/guia_modelo_powerbi.md`.

| Página | Cambio |
|---|---|
| 1 · Resumen | Filtro de página servicio_calibrado + campeón; "SKU en riesgo (< plazo)" sustituida por `Productos urgentes` (23); líneas con las últimas 16 semanas por filtrado avanzado (el filtro relativo deja el gráfico vacío porque los datos acaban en 2016); título de columnas escrito a mano |
| 2 · Precisión | `es_campeon` pasa de filtro de página a filtro de visual en las 4 tarjetas, para que las barras comparen los 4 modelos |
| 3 · Política | Sin filtro de política en la página; servicio_calibrado solo en las tarjetas "Nivel de servicio de ciclo" y "Ahorro vs regla simple ($)" (esta sumaba las 6 políticas y daba −$670 k; ahora $19 k); barras por `etiqueta` |
| 4 · Detalle por SKU | Drill-through con `sku_id` + `tienda_id`; P95 como tercera línea del gráfico |
| Todas | Borrados 4 cuadros de texto vacíos (uno por página) que tapaban parte de los gráficos |

**Cifras de control** con los filtros bien puestos: pedido $71,6 k / 34.536 uds,
fill rate 98,3 %, servicio de ciclo 96,3 %, WAPE 30,6 %, mejora frente a la media
móvil +11 %, stock disponible 64.376 uds y 23 productos urgentes.

---

## 2026-12-08 · Fiabilidad de la simulación de la política de pedido

### Resumen

Una revisión encontró tres puntos que hacían la simulación **más optimista o menos
justa** de lo que debía. Se han corregido, se ha regenerado todo y se han
actualizado las tablas de Power BI.

| | Antes | Ahora |
|---|---|---|
| Servicio de ciclo de la política "Servicio 95 %" | 96,7 % | **96,3 %** |
| Stock medio "Servicio 95 %" | 89,4 k$ | **119,2 k$** |
| Coste total "Servicio 95 %" | 57,5 k$ | **64,7 k$** |
| Ahorro de stock de LightGBM frente a la regla simple, a igual servicio | −30 % | **−24 %** (calibrada) / **−22 %** (interpolada al 95 %) |
| Ahorro de coste de LightGBM frente a la regla simple | −24 % | **−22 %** / **−18 %** |

**¿Cambian las conclusiones?** La principal **no**: a igual servicio, la regresión
cuantílica con LightGBM sigue necesitando bastante menos stock y coste que la regla
simple, y sigue siendo el mejor método. Lo que cambia es **el tamaño** del ahorro
(un 22-24 % en vez de un 30 %) y las cifras absolutas de stock y coste, que suben
porque ahora se mide el stock real de la semana. También baja la ventaja del
mínimo coste frente al 95 % (−19 % de coste con +43 % de stock, antes −22 % y
+57 %). Hay que actualizar cualquier frase del porfolio o del CV que diga "30 %".

---

### Corrección 1 · El servicio de ciclo contaba semanas en las que era imposible fallar

**Qué pasaba.** El servicio de ciclo era "% de semanas sin ninguna unidad perdida",
contando **todas** las semanas. Pero en una semana sin demanda nunca se pierde nada,
y en las semanas anteriores al lanzamiento del SKU la demanda (que no existe) se
convertía en 0. Esas semanas sumaban "aciertos gratis".

*Ejemplo:* un SKU vende en 40 semanas de 52 y rompe en 2. Antes: 50 / 52 = 96,2 %.
Ahora: 38 / 40 = **95,0 %**.

**Qué se ha hecho.** Solo cuentan las semanas con el SKU ya lanzado **y** demanda
mayor que 0 (`src/politica/metricas.py`). La simulación guarda una columna
`lanzado` y se exporta a `fact_simulacion_stock`, junto con la medida de Power BI
corregida.

**Impacto.** Pequeño en esta muestra porque solo un 11 % de las semanas-serie no
tienen demanda (69.241 semanas evaluadas de 78.000): el servicio de "Servicio 95 %"
baja de 96,7 % a 96,3 %, y el de la regla simple igual. En una tienda con más
productos de baja rotación el error habría sido mucho mayor.

### Corrección 2 · "30 % menos stock a igual servicio" no estaba demostrado

**Qué pasaba.** La regla simple se calibraba en validación para llegar al 95 %
(colchón +80 %), pero las demás políticas eran cuantiles fijos (P95) sin calibrar.
Que acabaran con el mismo servicio en test era casualidad, y el documento mezclaba
cifras (decía 96,7 % en una tabla y 99,2 % en otra para LightGBM).

**Qué se ha hecho** (`src/politica/comparacion.py`):

1. **Calibración en validación** para **todas** las familias: cada una usa el
   menor colchón o cuantil que llega al 95 % en el año de validación. Las rejillas
   se han hecho más finas (cuantiles cada 1-2 puntos cerca del 95 %, colchones cada
   10 %) para que ninguna se pase mucho del objetivo.
2. **Interpolación al 95 % exacto en test** como comprobación: con la curva
   servicio-stock de cada familia se calcula el stock que da justo un 95 %.
3. La política "Servicio 95 %" de Power BI es ahora LightGBM **calibrado** (sale el
   P95). Las políticas "Servicio 80 %" y "Servicio 90 %" se llaman ahora **P80** y
   **P90**, porque son cuantiles fijos y no dan ese servicio (dan 86,5 % y 93,0 %).

**Impacto.**

| Política | Calibrada en validación: stock (servicio test) | Interpolada al 95 % |
|---|---|---|
| Regla simple | 157,2 k$ (96,3 %) | 140,3 k$ |
| Normal | 128,7 k$ (96,0 %) · −18 % | 121,5 k$ · −13 % |
| Cuantil de residuos | 127,1 k$ (95,6 %) · −19 % | 123,0 k$ · −12 % |
| **LightGBM** | **119,2 k$ (96,3 %) · −24 %** | **109,8 k$ · −22 %** |

Las dos formas coinciden: LightGBM ahorra un 22-24 % de stock. La ventaja frente al
cuantil de residuos es del 11 % al 95 % exacto (antes se decía 14 %).

### Corrección 3 · El coste de mantener stock usaba el stock del domingo y precios futuros

**3a. Stock de fin de semana en vez de stock medio.** El coste de mantenimiento y
el "stock medio" usaban el stock que quedaba el domingo por la noche, que es el
mínimo de la semana. El almacén y el capital están ocupados toda la semana.

*Ejemplo:* el lunes hay 10 unidades y se venden 4. El domingo quedan 6, pero
durante la semana hubo de media **8**.

Ahora se usa el **stock medio de la semana** suponiendo que la demanda llega
repartida por igual (`simulacion.stock_medio_semana`): *A − d/2* si no hay rotura y
*A² / 2d* si la hay (el stock se agota a mitad de semana). Se exporta como columna
`stock_medio` y las medidas de Power BI la usan.

**3b. Coste unitario con precios del futuro.** El coste unitario (60 % del precio)
se calculaba con el precio medio de **todo** el histórico, incluido el año de test.
Es una fuga de datos pequeña pero real: el coste de 2014 dependía de precios de
2016. Ahora se usa el **precio de referencia**: la media del precio solo hasta el
25-05-2014, el primer lunes simulado (`src/supuestos.precio_referencia`). Lo usan
la simulación y `dim_producto`, así que `dim_producto[precio_medio]` es ahora ese
precio de referencia.

**Impacto, paso a paso** (política "Servicio 95 %" = LightGBM P95 y regla simple +80 %):

| Paso | Servicio | Stock medio LightGBM | Stock medio regla simple | Coste total LightGBM | Coste total regla simple |
|---|---|---|---|---|---|
| Antes | 96,7 % | 89,6 k$ | 127,9 k$ | 57,4 k$ | 76,0 k$ |
| + servicio solo con demanda | 96,3 % | 89,6 k$ | 127,9 k$ | 57,4 k$ | 76,0 k$ |
| + stock medio de la semana | 96,3 % | 119,7 k$ | 158,0 k$ | 64,9 k$ | 83,6 k$ |
| + precio sin fuga (= ahora) | 96,3 % | **119,2 k$** | **157,2 k$** | **64,7 k$** | **83,2 k$** |

* El cambio grande es el stock medio: añade a todas las políticas más o menos la
  misma cantidad (media semana de venta, ~30 k$). El **ahorro absoluto** de
  LightGBM frente a la regla simple casi no cambia (**38 k$**), pero como la base es
  mayor, en porcentaje pasa del −30 % al −24 %.
* El precio sin fuga cambia el precio medio de cada SKU menos de un 1,5 % en la
  mitad de los SKU (máximo ±14 %), y el total menos de un 1 %.
* La fila "Antes" da 89,6 k$ y no los 89,4 k$ publicados: la rejilla de cuantiles
  más fina cambia ligeramente cómo se ordenan los cuantiles que se cruzan. El
  efecto es del 0,2 %.

### De paso · Supuestos en un solo sitio

`PCT_COSTE` y `TASA_MANTENIMIENTO` estaban repetidos en `src/politica/config.py` y
`src/exportar/config.py`. Si alguien cambiaba uno y no el otro, la simulación y
Power BI darían costes distintos sin avisar. Ahora están **solo** en
`src/supuestos.py` (junto con el plazo y la fecha de corte del precio) y los dos
módulos los importan.

### Herramientas nuevas

* **Hook de ruff** (`.claude/settings.json` + `.claude/hooks/ruff_hook.py`): cada
  vez que Claude Code edita un `.py`, se ejecutan `ruff format` y `ruff check
  --fix`; si quedan errores, Claude los ve y los corrige. Configuración en
  `pyproject.toml`; `ruff` añadido a `requirements.txt`. Se ha formateado todo el
  código una vez y se han corregido los avisos (lambdas dentro de bucles, `zip`
  sin `strict`).
* **Skill `regenerar-y-validar`** (`.claude/skills/regenerar-y-validar/SKILL.md`):
  ejecuta en orden datos, backtest de previsión, política y exportación, pasa los
  tests y compara las cifras de control con la ejecución anterior
  (`python -m src.exportar.comparar_control`).
* **Control cruzado en la exportación:** `src/exportar` recalcula los KPI de la
  política objetivo con las fórmulas de las medidas DAX y **falla** si no coinciden
  con los de la simulación (antes comparaba con cifras escritas a mano).
* **Tests nuevos** (`tests/test_politica.py`) para el stock medio, el servicio de
  ciclo, el precio de referencia, la calibración y la interpolación.

### Qué no cambia

* Los datos procesados (`data/procesado/`) y la previsión (`output/prevision/`)
  salen idénticos: WAPE de LightGBM 30,6 %, cobertura P90 88,9 %.
* La calibración de los cuantiles (cobertura del P95 en test: 94,7 %).
* Los parámetros elegidos: colchón +80 %, P95, y mínimo coste P99 / P99,5.
* El número de filas de todas las tablas de Power BI.
