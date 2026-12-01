"""Arma las tablas de contenido a partir de las anotaciones y las transcripciones.

La clasificación de cada tramo se escribe en datos/anotaciones.csv (a mano o con
ayuda de un asistente) leyendo datos/transcripciones/. Este programa la comprueba
(cada cita debe aparecer literalmente en la transcripción) y genera:

    datos/radios.csv        una fila por noticia o anuncio
    datos/radios_aparte.csv música, publicidad de la propia radio y ruido

Uso:  .venv\\Scripts\\python.exe scripts\\armar_radios_csv.py
"""

import csv
import json
import re
import sys
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datos"
CATALOGO = RAIZ / "insumos-clase2" / "radios.csv"
PRINCIPALES = {"noticia", "anuncio"}
APARTE = {"música", "publicidad", "ruido"}


def simplificar(texto):
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sin_tildes.lower()).strip("-")


def leer_csv(ruta):
    with ruta.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def escribir_csv(ruta, columnas, filas):
    # utf-8-sig para que Excel muestre bien las tildes
    with ruta.open("w", encoding="utf-8-sig", newline="") as f:
        escritor = csv.DictWriter(f, columnas, extrasaction="ignore")
        escritor.writeheader()
        escritor.writerows(filas)


def main():
    radios = {simplificar(r["medio"]): r for r in leer_csv(CATALOGO)}
    principales, aparte, errores = [], [], []

    for n, a in enumerate(leer_csv(DATOS / "anotaciones.csv"), start=2):
        radio = radios.get(a["audio"].split("_", 1)[-1])
        ruta = DATOS / "transcripciones" / f"{a['audio']}.json"
        if radio is None or not ruta.is_file():
            errores.append(f"línea {n}: no se reconoce el audio {a['audio']}")
            continue
        segmentos = json.loads(ruta.read_text(encoding="utf-8"))["segmentos"]
        texto = " ".join(s["texto"] for s in segmentos)
        if a["cita"] and a["cita"] not in texto:
            errores.append(f"línea {n}: la cita no está en la transcripción: {a['cita']}")
        if a["tipo"] in PRINCIPALES and not a["cita"]:
            errores.append(f"línea {n}: falta la cita")
        if a["tipo"] not in PRINCIPALES | APARTE:
            errores.append(f"línea {n}: tipo desconocido: {a['tipo']}")
        fila = {
            "radio": radio["medio"],
            "provincia": radio["provincia"],
            "minuto": a["inicio"],
            "hasta": a["fin"],
            "tipo": a["tipo"],
            "tema": a["tema"],
            "lugar": a["lugar"],
            "cita_literal": a["cita"],
        }
        (principales if a["tipo"] in PRINCIPALES else aparte).append(fila)

    if errores:
        sys.exit("\n".join(errores))

    escribir_csv(
        DATOS / "radios.csv",
        ["radio", "provincia", "minuto", "tipo", "tema", "lugar", "cita_literal"],
        principales,
    )
    escribir_csv(
        DATOS / "radios_aparte.csv",
        ["radio", "provincia", "minuto", "hasta", "tipo", "tema", "cita_literal"],
        aparte,
    )
    print(f"datos/radios.csv: {len(principales)} filas")
    print(f"datos/radios_aparte.csv: {len(aparte)} filas")
    print("Todas las citas aparecen en las transcripciones.")


if __name__ == "__main__":
    main()
