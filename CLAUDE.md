# StockSentinel

Sistema de previsión de demanda y optimización de stock para comercio pequeño. Proyecto de porfolio para perfil de analista de datos/BI.

## Idioma y estilo
- Código, comentarios, nombres de variables y documentación en **español** (sin tildes ni ñ en identificadores).
- Python 3.12.3 con entorno virtual `.venv` y `requirements.txt` con versiones fijadas.
- Scripts `.py` (no notebooks), ejecutables desde VS Code.
- Estilo PEP 8, type hints y docstrings formato Google en todas las funciones.
- Comentarios que expliquen el *porqué*, no el *qué*.
- Formato y lint con **ruff** (configuración en `pyproject.toml`). Un hook de Claude Code (`.claude/settings.json` → `.claude/hooks/ruff_hook.py`) ejecuta `ruff format` y `ruff check --fix` en cada `.py` editado; si quedan errores, hay que corregirlos antes de seguir.

## Estructura de carpetas
```
data/raw/          # M5 original, no se versiona
data/procesado/    # muestra semanal
src/datos/         # carga y preparación
src/prevision/     # modelos y backtest
src/politica/      # política de pedido y simulación
src/supuestos.py   # supuestos de negocio comunes (coste, mantenimiento, plazo)
src/exportar/      # salida Parquet para Power BI
output/powerbi/    # tablas finales
docs/              # explicaciones y decisiones (docs/cambios.md = registro de cambios)
```

## Datos
- M5 (Walmart): tiendas CA_1, TX_1, WI_1; 3 categorías; 500 SKU comunes.
- Grano semanal (lunes a domingo), horizonte 1 a 4 semanas.
- Nunca usar datos posteriores al origen de previsión (sin fuga de datos).

## Modelos y validación
- Naive estacional, media móvil de 4 semanas (referencia), Holt-Winters y LightGBM.
- Backtest con 13 orígenes cada 4 semanas (mayo 2015 a mayo 2016).
- Métricas: MAE, WAPE, sesgo y cobertura de cuantiles P50/P80/P90/P95.

## Política de pedido (supuestos)
- Pedido los lunes, plazo de entrega 1 semana.
- Coste de compra 60 % del precio de referencia (media hasta el 25-05-2014, sin fuga); mantener stock 25 % anual sobre el stock medio de la semana; venta perdida = margen.
- Los supuestos se definen **solo** en `src/supuestos.py`.
- Servicio de ciclo = % de semanas con demanda (y SKU ya lanzado) sin ninguna unidad perdida.
- Las políticas se comparan **a igual servicio**: calibradas al 95 % en validación e interpoladas en test.
- Política principal: servicio 95 %. Comparativa: cuantil de mínimo coste.

## Salida Power BI
- Parquet en `output/powerbi/` con el modelo en estrella acordado (fact_ventas, fact_prevision, fact_simulacion_stock, fact_pedido y dimensiones).

## Después de tocar código
- Usar siempre la skill local de regeneración y validación (está en `.claude/skills/`, es privada y no se versiona) tras cambiar algo en `src/` o en los supuestos: regenera datos, previsión, política y exportación, y compara las cifras de control con el `_metadata.json` anterior.
- Si las cifras cambian a propósito, documentarlo en `docs/cambios.md` y actualizar las cifras de control de `PowerBI/guia_modelo_powerbi.md`.

## Git
- Commits pequeños con mensaje en español en imperativo.
- No subir `data/raw/`, `.venv/` ni las skills (`.claude/skills/`).
- Preguntar siempre antes de hacer push.
