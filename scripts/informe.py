"""Genera informe/informe.docx (dos páginas) con las cifras de los CSV de datos/.

El texto interpretativo está escrito aquí para los datos del 30/11/2026: si los
CSV cambian, hay que revisarlo.

Uso:  .venv\\Scripts\\python.exe scripts\\informe.py
"""

import csv
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datos"
SALIDA = RAIZ / "informe" / "informe.docx"
AZUL = RGBColor(0x1F, 0x3A, 0x5F)
MESES = {"09": "Setiembre", "12": "Diciembre", "02": "Febrero", "04": "Abril", "05": "Mayo"}


def leer(nombre):
    with (DATOS / nombre).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def segundos(reloj):
    m, s = reloj.split(":")
    return int(m) * 60 + int(s)


def reloj(s):
    return f"{s // 60}:{s % 60:02d}"


def preparar(doc):
    seccion = doc.sections[0]
    seccion.page_width, seccion.page_height = Cm(21), Cm(29.7)
    for lado in ("top_margin", "bottom_margin"):
        setattr(seccion, lado, Cm(2))
    seccion.left_margin = seccion.right_margin = Cm(2.2)
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "Calibri", Pt(11)
    normal.paragraph_format.space_after = Pt(5)
    normal.paragraph_format.line_spacing = 1.05
    for nombre, tam in (("Title", 17), ("Heading 1", 13)):
        estilo = doc.styles[nombre]
        estilo.font.name, estilo.font.size, estilo.font.color.rgb = "Calibri", Pt(tam), AZUL
        estilo.font.bold = True
        fuentes = estilo.element.rPr.rFonts
        for atributo in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            fuentes.attrib.pop(qn(atributo), None)
        estilo.paragraph_format.space_before = Pt(0 if nombre == "Title" else 9)
        estilo.paragraph_format.space_after = Pt(4)
        estilo.paragraph_format.keep_with_next = True
    bordes = doc.styles["Title"].element.pPr.find(qn("w:pBdr"))
    if bordes is not None:
        bordes.getparent().remove(bordes)
    for nombre in ("List Bullet",):
        doc.styles[nombre].paragraph_format.space_after = Pt(2)


def sombrear(celda, color):
    relleno = OxmlElement("w:shd")
    relleno.set(qn("w:val"), "clear")
    relleno.set(qn("w:fill"), color)
    celda._tc.get_or_add_tcPr().append(relleno)


def tabla(doc, encabezados, filas, anchos):
    t = doc.add_table(rows=1 + len(filas), cols=len(encabezados))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for i, fila in enumerate([encabezados, *filas]):
        for j, valor in enumerate(fila):
            celda = t.cell(i, j)
            celda.width = Cm(anchos[j])
            p = celda.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.CENTER
            letra = p.add_run(str(valor))
            letra.font.size = Pt(10)
            letra.bold = i == 0
            if i == 0:
                sombrear(celda, "D9E2F3")
    # repetir el encabezado si la tabla pasa de página
    marca = OxmlElement("w:tblHeader")
    t.rows[0]._tr.get_or_add_trPr().append(marca)


def nota(doc, texto):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(2)
    letra = p.add_run(texto)
    letra.font.size, letra.italic = Pt(9), True


def parrafo(doc, rotulo, texto, estilo=None):
    p = doc.add_paragraph(style=estilo)
    if rotulo:
        p.add_run(rotulo + " ").bold = True
    p.add_run(texto)
    return p


def main():
    defensoria = leer("defensoria.csv")
    principales, aparte = leer("radios.csv"), leer("radios_aparte.csv")

    doc = Document()
    preparar(doc)
    doc.add_paragraph("Conflictos sociales en Amazonas y lo que sonó en dos radios", style="Title")

    doc.add_heading("Pregunta", level=1)
    doc.add_paragraph(
        "¿Cuántos conflictos sociales registra la Defensoría del Pueblo en Amazonas y aparecen "
        "noticias o anuncios sobre ellos en una muestra de radios de la región?"
    )

    doc.add_heading("Fuentes y cómo se extrajeron", level=1)
    parrafo(
        doc,
        "Defensoría del Pueblo.",
        "Reportes mensuales de conflictos sociales N.° 259, 262, 264, 266 y 267 (setiembre y "
        "diciembre de 2025; febrero, abril y mayo de 2026), en extractos escaneados de cinco "
        "páginas (defensoria.gob.pe, sección Reportes). Se leyeron con PaddleOCR 3.7.0 en CPU. "
        "Un programa ubica las columnas con las líneas de cada cuadro. Del Cuadro N.° 3 se "
        "generó defensoria.csv; en los cinco meses, las regiones suman la fila TOTAL y "
        "activos más latentes dan el total.",
    )
    parrafo(
        doc,
        "Radios.",
        "El catálogo de radios entregado en clase (proyecto Tremor, licencia MIT) marca cuáles "
        "respondieron el 30 de noviembre. Se eligieron dos de Amazonas, de provincias distintas, "
        "y se grabaron a la vez 5 minutos de cada una el 30/11/2026 hacia las 21:30. Se "
        "transcribieron con faster-whisper 1.2.1 (modelo small). Un asistente de IA (Claude) "
        "clasificó los tramos leyendo las transcripciones; un programa comprobó que cada cita "
        "figure en ellas. Los programas se escribieron con el mismo asistente.",
    )

    doc.add_heading("Tabla 1. Conflictos sociales según la Defensoría", level=1)
    por_mes = {}
    for f in defensoria:
        if f["region"] in ("TOTAL", "Amazonas"):
            por_mes.setdefault(f["mes"], {})[f["region"]] = f
    filas = []
    for mes, d in sorted(por_mes.items()):
        pais, amazonas = d["TOTAL"], d["Amazonas"]
        filas.append(
            [
                f"{MESES[mes[-2:]]} {mes[:4]}",
                pais["total"],
                amazonas["total"],
                amazonas["activos"],
                amazonas["latentes"],
                f"{100 * int(amazonas['total']) / int(pais['total']):.1f} %".replace(".", ","),
            ]
        )
    tabla(
        doc,
        ["Mes", "Perú: total", "Amazonas: total", "Activos", "Latentes", "Peso de Amazonas"],
        filas,
        [3.6, 2.3, 2.8, 2.0, 2.0, 3.1],
    )
    nota(doc, "Fuente: Cuadro N.° 3 de cada reporte (datos/defensoria.csv). Los meses no son consecutivos.")

    p = doc.add_paragraph()
    p.add_run().add_break(WD_BREAK.PAGE)
    p.paragraph_format.space_after = Pt(0)

    doc.add_heading("Tabla 2. Contenido de las grabaciones", level=1)
    radios = {}
    for f in aparte + principales:
        radios.setdefault((f["radio"], f["provincia"]), []).append(f)
    filas = []
    for (radio, provincia), tramos in sorted(radios.items()):
        tiempo = dict.fromkeys(("música", "publicidad", "anuncio", "ruido"), 0)
        inicios = sorted(segundos(t["minuto"]) for t in tramos)
        for t in tramos:
            # los anuncios no traen hora final: duran hasta el tramo siguiente o el fin
            ini = segundos(t["minuto"])
            fin = segundos(t["hasta"]) if t.get("hasta") else next((i for i in inicios if i > ini), 300)
            tiempo[t["tipo"]] += fin - ini
        noticias = sum(t["tipo"] == "noticia" for t in tramos)
        filas.append([radio, provincia, *(reloj(v) for v in tiempo.values()), noticias])
    tabla(
        doc,
        ["Radio", "Provincia", "Música", "Cuñas propias", "Anuncio", "Dudoso", "Noticias"],
        filas,
        [4.3, 2.7, 1.7, 2.1, 1.8, 1.6, 1.7],
    )
    nota(doc, "Duración en minutos:segundos, aproximada. Fuente: datos/radios.csv y datos/radios_aparte.csv.")
    for a in principales:
        parrafo(
            doc,
            "Único anuncio.",
            f"{a['radio']}, minuto {a['minuto']}, publicidad de un salón de estética. "
            f"Cita según la transcripción: «{a['cita_literal']}».",
        )

    doc.add_heading("Hallazgo", level=1)
    meses = sorted(por_mes)
    inicial = por_mes[meses[0]]["Amazonas"]["total"]
    posteriores = {por_mes[m]["Amazonas"]["total"] for m in meses[1:]}
    ultimo = por_mes[meses[-1]]["Amazonas"]
    doc.add_paragraph(
        f"En los reportes revisados, Amazonas pasa de {inicial} conflictos en setiembre de 2025 "
        f"a {'/'.join(sorted(posteriores))} en diciembre, y marca esa misma cifra en febrero, abril "
        f"y mayo de 2026. En mayo, {ultimo['latentes']} de {ultimo['total']} figuran como "
        "latentes. En los 10 minutos grabados no se identificó ninguna noticia ni anuncio sobre "
        "conflictos: predominó la música. Esto no demuestra que las radios no informen sobre "
        "ellos; la muestra es mínima, nocturna y seis meses posterior al último reporte usado."
    )

    doc.add_heading("Limitaciones y errores corregidos", level=1)
    parrafo(doc, "", "Errores detectados al comparar con los escaneos y corregidos en el programa:")
    for rotulo, texto in (
        ("Columnas mezcladas:", "en tablas con celdas de varios renglones y en listas de acciones, varios registros quedaban fundidos."),
        ("Guiones:", "se perdían o se leían como otro signo; en abril de 2026 un guion salió como «1»."),
        ("Filas partidas o unidas:", "en el Cuadro 3 de mayo cada fila salía en dos líneas; en marzo, cuadros enteros quedaban mezclados."),
        ("Audio:", "el filtro de voz de Whisper dejaba muy poco texto; se transcribió sin él."),
    ):
        parrafo(doc, rotulo, texto, "List Bullet")
    parrafo(doc, "", "Lo que sigue limitando los resultados:")
    for texto in (
        "Solo se usan cinco de los diez reportes. Las sumas no garantizan el resto del texto: persisten errores en gráficos, fechas verticales, encabezados y tildes.",
        "En el reporte de agosto de 2025 (no usado aquí), una fila del cuadro de heridos quedó mal armada tras los últimos cambios y no se corrigió.",
        "En defensoria.csv se unificó «Multiregional» (febrero) como «Multirregional».",
        "Nadie contrastó las transcripciones escuchando los audios. Los minutos son aproximados, los tramos sin texto se supusieron música y la cita puede contener errores.",
    ):
        doc.add_paragraph(texto, style="List Bullet")

    SALIDA.parent.mkdir(exist_ok=True)
    doc.save(SALIDA)
    print(f"Guardado {SALIDA.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
