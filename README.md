# Almacén | Calidad de datos comerciales

Prototipo educativo de Tomás Vega desarrollado con asistencia de IA. Trabaja con datos ficticios de ocho tiendas. Los códigos se generan para practicar el dígito de control y no acreditan registro comercial.

## Resultados del ensayo reproducible

| Clasificación inicial | Filas |
| --- | ---: |
| Altas en el catálogo | 800 |
| Posibles duplicados | 100 |
| Envasados sin EAN | 50 |
| Dígito de control incorrecto | 50 |

El 80 % de altas refleja la composición de la muestra sintética. Para medir la precisión con datos reales se necesitarían ejemplos etiquetados de forma independiente.

## Ejecución en PowerShell

Descomprime la carpeta y abre PowerShell dentro de ella. Usa Python 3.12 o 3.14.

```powershell
py -m pip install -r requirements.txt
py -m streamlit run panel.py --server.address localhost
```

Si no hay ensayos, abre la barra lateral y pulsa **Crear demostración**. Detén el servidor con Ctrl+C. Para reutilizar un ensayo anterior, coloca los módulos junto a su carpeta ensayo_v08_* y elige el ensayo en la barra lateral.

## Recorrido de demostración

1. En Resumen comprueba los 800 productos y 200 casos pendientes. Hay 100 posibles duplicados, 50 códigos sin EAN y 50 con dígito incorrecto. Son proporciones diseñadas para el ejercicio.
2. En Revisión filtra por Posible duplicado y abre la fila 801 de un ensayo nuevo. Compara marca, variante, contenido y EAN. Las similitudes de texto son orientativas.
3. Selecciona Vincular, explica la coincidencia y guarda. Historial mostrará SKU-00001 y la evidencia. El resumen mostrará 199 pendientes. Si ya resolviste esa fila desde la consola, consulta el historial.
4. En Catálogo busca Zero o filtra por categoría y descarga el resultado. Importa el EAN como texto en Excel para conservar los ceros iniciales.

## Diseño

- utilidades.py contiene las funciones compartidas de normalización de nombres y guardado de JSON.
- catalogo.py y validacion.py definen atributos, unidades, duplicados y controles EAN.
- persistencia.py crea el esquema SQLite. procesamiento.py genera el CSV de entrada, normaliza con Pandas y conserva el original y la auditoría por fila.
- revision.py crea revision_v09.sqlite3 a partir de catalogo.sqlite3. La vista por_revisar excluye las filas resueltas. El historial registra una decisión por fila en UTC.
- panel.py presenta las cuatro vistas. Las coincidencias aproximadas usan SequenceMatcher sobre nombre, marca y variante. Solo se permite vincular candidatos identificados como posibles duplicados con EAN coincidente.

## Pruebas y SQL

```powershell
py -m unittest catalogo validacion persistencia procesamiento revision
py revision.py --sql "SELECT motivo, COUNT(*) FROM por_revisar GROUP BY motivo"
```

Si hay varias carpetas añade --ensayo seguido del nombre elegido. Se puede crear otra muestra con py procesamiento.py --demo.

## Alcance

Aplicación local para un usuario. Sin edición del maestro, reversión desde la interfaz, conexión a ventas reales ni importación libre desde el panel. Los descartes quedan documentados en la copia. Las búsquedas aproximadas no fusionan productos. No publiques datos de terceros. El archivo .gitignore excluye los ensayos y las bases locales.
