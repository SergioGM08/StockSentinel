# Arreglo de filtros del informe · paso a paso

Lista para hacer a mano en Power BI Desktop. Tarda unos 20 minutos. Ve tachando.

**Cómo marcar un valor en un filtro:** en el panel **Filtros**, abre la tarjeta del
campo, deja "Tipo de filtro: Filtrado básico" y **marca la casilla** del valor. La
cabecera del filtro debe pasar de "es (Todas)" a "es servicio_calibrado" o "es True".

## 1. Páginas 1 y 4: política y modelo fijos
En cada una de las dos páginas, con ningún visual seleccionado (clic en el fondo):
- [ ] **Filtros en esta página** → `dim_politica[tipo]` → marca **servicio_calibrado**.
- [ ] **Filtros en esta página** → `dim_modelo[es_campeon]` → marca **True**.
  (Si no están, arrástralos desde el panel Datos.)

## 2. Página 2: campeón solo en las tarjetas
- [ ] **Filtros en esta página** → `es_campeon` → pasa el ratón y pulsa la **X** para quitarlo.
- [ ] Selecciona cada una de las 4 tarjetas (WAPE, Mejora vs media móvil, Sesgo, Cobertura P90) → **Filtros en este objeto visual** → arrastra `dim_modelo[es_campeon]` → marca **True**.
  Truco: pon el filtro en una tarjeta, cópiala (Ctrl+C / Ctrl+V) y cambia la medida, el filtro viaja con ella.
- [ ] Las barras de WAPE por modelo deben enseñar 4 barras.

## 3. Página 3: política solo en una tarjeta
- [ ] **Filtros en esta página** → quita cualquier filtro de `tipo`, `etiqueta` o `es_objetivo`.
- [ ] Tarjeta **Nivel de servicio de ciclo** → **Filtros en este objeto visual** → `dim_politica[tipo]` → marca **servicio_calibrado**. Debe dar **96,3 %**.
- [ ] Tarjeta **Ahorro vs regla simple ($)** → el mismo filtro de visual (servicio_calibrado). Debe dar unos **$19 k**.
- [ ] En las barras/columnas (y la dispersión o matriz), cambia el eje: quita `tipo` y arrastra `dim_politica[etiqueta]`.

## 4. Página 1: líneas de 16 semanas y título de columnas
- [ ] Gráfico de líneas → **Filtros en este objeto visual** → `dim_fecha[semana_inicio]` → **Filtrado avanzado** → "es posterior o igual a" **01/02/2016** → Aplicar filtro.
  No uses "Fecha relativa": cuenta desde hoy y los datos acaban en mayo de 2016, así que el gráfico se queda vacío.
- [ ] Gráfico de columnas → **Formato → General → Título → Texto** → escribe `Pedido recomendado ($) por categoría`.

## 5. Tarjeta de productos urgentes (página 1)
- [ ] Selecciona la tarjeta "SKU en riesgo (< plazo)" → en el pozo **Campos**, quita la medida y arrastra `_Medidas[Productos urgentes]`. Debe dar **23**.
- [ ] Si tenía tooltip de ayuda, cámbialo también por la medida `Ayuda …` que corresponda (si existe una para Productos urgentes).

## 6. Drill-through a la página 4
- [ ] Ve a la página 4, clic en el fondo → panel **Visualizaciones → Obtener detalles** (o "Exploración en profundidad").
- [ ] Arrastra `dim_producto[sku_id]` y `dim_tienda[tienda_id]` a **Agregar campos de obtención de detalles aquí**. Deja **Mantener todos los filtros** activado.
- [ ] Prueba: en una tabla o barra de otra página, clic derecho en un producto → **Obtener detalles → 4 Detalle por SKU**. Arriba a la izquierda sale solo el botón "Atrás".

## 7. Página 4: P95 y cuadros de texto
- [ ] Gráfico de líneas → arrastra `_Medidas[Previsión P95]` a **Eje Y** (tercera línea) y renómbrala en el visual como "Para ir seguros". Ponle línea discontinua en Formato → Líneas.
  Opción banda: en lugar de tercera línea, Formato → **Barras de error** → serie `Previsión P50` → límite superior `Previsión P95`, límite inferior `Previsión P50`, estilo de barra **Área**.
- [ ] Los cuadros de texto vacíos (eran 4): selecciona cada uno y pulsa **Supr**. Si quieres el texto "Sobre este producto", usa una **Tarjeta de varias filas** con `categoria`, `clase_abc`, `patron_demanda` y `precio_medio`, que sí cambia con el producto.

## 8. Comprobación y guardar
Con los filtros bien puestos deben salir:

| Cifra | Valor |
|---|---|
| Pedido recomendado | $71,6 k / 34.536 uds |
| Productos urgentes | 23 |
| Fill rate | 98,3 % |
| Nivel de servicio de ciclo | 96,3 % |
| WAPE (campeón) | 30,6 % |
| Mejora vs media móvil | +11 % |
| Stock disponible | 64.376 uds |

- [ ] **Guarda con Ctrl+S.**
