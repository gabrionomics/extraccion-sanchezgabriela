"""Lee PDFs escaneados con PaddleOCR y guarda el texto de cada página.

Uso (desde la carpeta del repositorio):
    .venv\\Scripts\\python.exe scripts\\ocr_pdfs.py                 # todos los PDFs
    .venv\\Scripts\\python.exe scripts\\ocr_pdfs.py ruta\\a\\uno.pdf  # solo ese

Salida: datos/ocr/<nombre del PDF>/pagina-NN.txt
Cada línea del archivo es un renglón de la página. En las tablas, cada línea
es una fila: las columnas se separan con " | ", las celdas vacías se conservan
y las celdas de varios renglones se unen (ver tablas.py).
"""

import argparse
import os
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import tablas

RAIZ = Path(__file__).resolve().parent.parent
ENTRADA = RAIZ / "insumos-clase2" / "pdfs-escaneados"
SALIDA = RAIZ / "datos" / "ocr"
DPI = 150

# Usa los modelos ya descargados sin consultar el servidor en cada arranque.
os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")

_ocr = None  # un modelo por proceso


def iniciar_proceso(hilos):
    global _ocr
    os.environ["OMP_NUM_THREADS"] = str(hilos)
    from paddleocr import PaddleOCR

    _ocr = PaddleOCR(
        text_detection_model_name="PP-OCRv5_mobile_det",
        text_recognition_model_name="latin_PP-OCRv5_mobile_rec",
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        device="cpu",
        cpu_threads=hilos,
    )


def reconocer(imagen):
    """Pasa PaddleOCR por una imagen BGR y devuelve (fragmentos, puntajes)."""
    resultado = _ocr.predict(imagen)[0]
    fragmentos = []
    for texto, caja in zip(resultado["rec_texts"], resultado["rec_polys"]):
        xs, ys = [float(p[0]) for p in caja], [float(p[1]) for p in caja]
        if texto.strip():
            fragmentos.append(
                {"texto": texto.strip(), "x0": min(xs), "x1": max(xs), "y0": min(ys), "y1": max(ys)}
            )
    return fragmentos, [float(p) for p in resultado["rec_scores"]]


def separar_celdas(imagen, fragmento, cortes):
    """Vuelve a leer por partes un fragmento que abarca varias celdas."""
    import cv2

    y0, y1 = max(0, int(fragmento["y0"]) - 3), int(fragmento["y1"]) + 4
    bordes = [max(0, int(fragmento["x0"]) - 3), *cortes, int(fragmento["x1"]) + 4]
    partes = []
    for x0, x1 in zip(bordes, bordes[1:]):
        recorte = imagen[y0:y1, x0 + 4 : x1 - 4]
        recorte = cv2.resize(recorte, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        recorte = cv2.copyMakeBorder(recorte, 20, 20, 20, 20, cv2.BORDER_REPLICATE)
        leidos, _ = reconocer(recorte)
        if not leidos:
            return [fragmento]  # mejor conservar la lectura original que perder texto
        texto = " ".join(f["texto"] for f in sorted(leidos, key=lambda f: f["x0"]))
        partes.append({**fragmento, "texto": texto, "x0": x0, "x1": x1})
    return partes


def renglones_de_texto(fragmentos):
    """Agrupa en renglones el texto que está fuera de las tablas."""
    if not fragmentos:
        return []
    alto_tipico = tablas.alto_de_letra(fragmentos)
    salida = []
    for renglon in tablas._renglones(fragmentos, alto_tipico):
        renglon.sort(key=lambda f: f["x0"])
        linea = renglon[0]["texto"]
        for previo, f in zip(renglon, renglon[1:]):
            hueco = f["x0"] - previo["x1"]
            linea += (" | " if hueco > alto_tipico else " ") + f["texto"]
        salida.append((min((f["y0"] + f["y1"]) / 2 for f in renglon), linea))
    return salida


def armar_pagina(imagen, fragmentos):
    """Ordena de arriba abajo el texto suelto y las filas de las tablas."""
    lineas = []
    libres = fragmentos
    for tabla in tablas.detectar_tablas(imagen):
        dentro = [f for f in libres if tablas.en_tabla(f, tabla)]
        if not dentro:
            continue
        libres = [f for f in libres if not tablas.en_tabla(f, tabla)]
        tablas.descartar_falsas_columnas(tabla, dentro)
        separados = []
        for f in dentro:
            cortes = tablas.cortes(f, tabla)
            separados += separar_celdas(imagen, f, cortes) if cortes else [f]
        lineas += tablas.filas_de_tabla(imagen, tabla, separados)
    lineas += renglones_de_texto(libres)
    return [linea for _, linea in sorted(lineas, key=lambda par: par[0])]


def leer_pagina(pdf, indice):
    import numpy as np
    import pypdfium2 as pdfium

    inicio = time.time()
    documento = pdfium.PdfDocument(pdf)
    try:
        imagen = documento[indice].render(scale=DPI / 72).to_pil().convert("RGB")
    finally:
        documento.close()
    imagen = tablas.enderezar(np.ascontiguousarray(np.array(imagen)[:, :, ::-1]))  # BGR
    fragmentos, puntajes = reconocer(imagen)
    lineas = armar_pagina(imagen, fragmentos)

    destino = SALIDA / Path(pdf).stem / f"pagina-{indice + 1:02d}.txt"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text("".join(l + "\n" for l in lineas), encoding="utf-8")

    confianza = statistics.mean(puntajes) if puntajes else 0.0
    return destino, len(lineas), confianza, time.time() - inicio


def main():
    import pypdfium2 as pdfium

    nucleos = os.cpu_count() or 1
    parser = argparse.ArgumentParser(description="OCR de PDFs escaneados con PaddleOCR")
    parser.add_argument("pdfs", nargs="*", type=Path, help="PDFs a leer (por defecto, todos)")
    parser.add_argument(
        "--procesos",
        type=int,
        default=min(2, nucleos),
        help="páginas leídas a la vez; cada proceso carga su modelo y usa memoria (por defecto 2)",
    )
    args = parser.parse_args()
    if args.procesos < 1:
        parser.error("--procesos debe ser 1 o más")

    pdfs = args.pdfs or sorted(ENTRADA.glob("*.pdf"))
    if not pdfs:
        sys.exit(f"No hay PDFs en {ENTRADA}")

    tareas = []
    for pdf in pdfs:
        if not pdf.is_file():
            sys.exit(f"No existe el archivo: {pdf}")
        documento = pdfium.PdfDocument(str(pdf))
        tareas += [(str(pdf), i) for i in range(len(documento))]
        documento.close()

    procesos = min(args.procesos, len(tareas))
    hilos = max(1, nucleos // procesos)
    print(f"{len(pdfs)} PDF, {len(tareas)} páginas, {procesos} procesos x {hilos} hilos", flush=True)

    inicio = time.time()
    fallos = 0
    with ProcessPoolExecutor(procesos, initializer=iniciar_proceso, initargs=(hilos,)) as grupo:
        pendientes = {grupo.submit(leer_pagina, *t): t for t in tareas}
        for futuro in as_completed(pendientes):
            pdf, indice = pendientes[futuro]
            try:
                destino, n, confianza, segundos = futuro.result()
                print(
                    f"{destino.relative_to(RAIZ)}: {n} renglones, "
                    f"confianza {confianza:.1%}, {segundos:.1f} s",
                    flush=True,
                )
            except Exception as error:
                fallos += 1
                print(f"ERROR en {Path(pdf).name}, página {indice + 1}: {error!r}", flush=True)

    print(f"Listo en {time.time() - inicio:.1f} s; páginas con error: {fallos}")
    sys.exit(1 if fallos else 0)


if __name__ == "__main__":
    main()
