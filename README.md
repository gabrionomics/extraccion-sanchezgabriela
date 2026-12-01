# Extracción: conflictos sociales y radios de Amazonas

Ejercicio de clase sobre extracción de datos de documentos escaneados y de radios en vivo.

**Pregunta:** ¿cuántos conflictos sociales registra la Defensoría del Pueblo en Amazonas y aparecen
noticias o anuncios sobre ellos en una muestra de radios de la región?

El resultado está en [informe/informe.docx](informe/informe.docx).

La presentación de 4 diapositivas está en [presentacion/presentacion.html](presentacion/presentacion.html).
Para verla, descarga el archivo y ábrelo en un navegador (GitHub solo muestra su código). La versión
en [Claude](https://claude.ai/artifact/NDvGVT8Wtouc1uR9MKd3fe) es privada: solo se abre si se comparte el acceso.

## Qué hice

1. Leí con PaddleOCR 10 reportes escaneados (50 páginas). Un programa endereza cada página y usa
   las líneas de los cuadros para ordenar filas y columnas.
2. Revisé las sumas de los cuadros con fila TOTAL y comparé varias páginas con el escaneo. Con los
   errores encontrados corregí el programa.
3. Elegí 5 reportes (259, 262, 264, 266 y 267) y generé `datos/defensoria.csv` a partir de su
   Cuadro N.° 3.
4. Grabé a la vez 5 minutos de dos radios de Amazonas (30/11/2026, hacia las 21:30): Radio Doble R
   96.3 (Chachapoyas) y Radio Calor Bagua Grande (Utcubamba).
5. Transcribí los audios con faster-whisper (modelo `small`) y clasifiqué cada tramo.
6. Escribí un informe de dos páginas.

**Uso de IA:** los programas, la clasificación de los tramos de radio y el informe se hicieron con
ayuda de Claude (Anthropic). La clasificación se hizo leyendo las transcripciones, sin escuchar los
audios.

## De dónde vienen los datos

| Dato | Origen |
|---|---|
| Reportes mensuales de conflictos sociales (agosto 2025 a julio 2026, extractos escaneados de 5 páginas) | [Defensoría del Pueblo del Perú](https://www.defensoria.gob.pe/categorias_de_documentos/reportes/), entregados en clase |
| Catálogo de 348 radios (`insumos-clase2/radios.csv`) | Proyecto [Tremor](https://github.com/nicosil02/tremor) de Nicolás Silva Andújar (licencia MIT), entregado en clase |
| Audios | Señal en vivo de las dos radios |

**No se incluyen** los PDFs, los audios, el entorno de Python ni las transcripciones (contienen
letras de canciones).

## Contenido

| Ruta | Qué es |
|---|---|
| `datos/ocr/` | Texto de las 50 páginas, un archivo por página (`\|` separa columnas) |
| `datos/ocr-seleccion/` | Copia de los 5 reportes elegidos |
| `datos/defensoria.csv` | Conflictos por región y mes (5 reportes) |
| `datos/anotaciones.csv` | Clasificación de cada tramo de radio |
| `datos/radios.csv` | Una fila por noticia o anuncio |
| `datos/radios_aparte.csv` | Música, cuñas de la propia radio y tramos dudosos |
| `scripts/` | Los programas |
| `informe/` | El informe en Word |

## Cómo repetirlo

Probado en Windows 10 de 64 bits con Python 3.9.13, solo con procesador. Todos los comandos se
ejecutan en PowerShell desde la carpeta del repositorio.

### 1. Preparar el entorno

```powershell
py -3.9 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

La primera ejecución descarga los modelos de PaddleOCR y Whisper (unos 500 MB). El entorno ocupa
alrededor de 1 GB.

Si un antivirus que inspecciona conexiones seguras provoca `CERTIFICATE_VERIFY_FAILED`, hay que
indicar a Python el certificado del antivirus. No desactives la verificación.

### 2. Leer los reportes

Copia los PDFs escaneados en `insumos-clase2\pdfs-escaneados\` y ejecuta (unos 10 minutos en un
procesador i5 de 4 núcleos):

```powershell
.venv\Scripts\python.exe scripts\ocr_pdfs.py
```

Si hay poca memoria, agrega `--procesos 1`.

Para rehacer la selección y la tabla de la Defensoría (el texto de los 5 reportes ya viene incluido):

```powershell
foreach ($n in 259,262,264,266,267) { Copy-Item "datos\ocr\reporte-$n-*" datos\ocr-seleccion -Recurse -Force }
```

```powershell
.venv\Scripts\python.exe scripts\defensoria_csv.py
```

### 3. Radios

```powershell
.venv\Scripts\python.exe scripts\grabar_radios.py
```

```powershell
.venv\Scripts\python.exe scripts\transcribir.py
```

Una grabación nueva tendrá otro contenido y otro nombre, así que no reproduce estos resultados.
Para armar sus tablas hay que **reemplazar** las filas de `datos\anotaciones.csv` por la
clasificación de los nuevos audios (paso manual) y luego ejecutar:

```powershell
.venv\Scripts\python.exe scripts\armar_radios_csv.py
```

Ese programa comprueba que cada cita aparezca en la transcripción. Con las anotaciones incluidas no
funciona en una copia nueva, porque las transcripciones originales no se publican. Los CSV
resultantes sí están en `datos/`.

### 4. Informe

```powershell
.venv\Scripts\python.exe scripts\informe.py
```

Las tablas salen de los CSV, pero el texto interpretativo está escrito en el programa para estos
datos. El comando sobrescribe `informe\informe.docx`.

## Limitaciones

- Las sumas correctas no garantizan que todo el texto esté bien. Persisten errores en gráficos,
  fechas verticales, encabezados y tildes.
- En `datos/ocr/`, la página 5 de agosto de 2025 tiene una fila mal armada en el cuadro de heridos.
  La correcta es `Caso: Huaripampa - Antamina (ÁNCASH). | - | - | - | 3 | 3 | -`.
- Algunos escaneos tienen inconsistencias propias (por ejemplo, el Cuadro 17 de agosto de 2025 suma
  100 y su total dice 98).
- La muestra de radio es mínima (10 minutos, de noche) y posterior a los reportes. No permite
  concluir qué informan las radios de la región.
- Las transcripciones no se contrastaron con el audio: las citas pueden tener errores.
