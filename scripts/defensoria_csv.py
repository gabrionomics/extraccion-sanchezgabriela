"""Pasa el Cuadro N° 3 (conflictos por región) del texto leído a datos/defensoria.csv.

Usa los reportes elegidos en datos/ocr-seleccion/ y comprueba que las regiones
sumen la fila TOTAL y que activos + latentes den el total de cada región.

Uso:  .venv\\Scripts\\python.exe scripts\\defensoria_csv.py
"""

import csv
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ENTRADA = RAIZ / "datos" / "ocr-seleccion"
SALIDA = RAIZ / "datos" / "defensoria.csv"
FILA = re.compile(r"^(.+?) \| (\d+) \| [\d.]+% \| (\d+) \| (\d+)$")
# Variantes de escritura que se unifican.
NOMBRES = {"Multiregional": "Multirregional"}


def main():
    filas, errores = [], []
    for carpeta in sorted(ENTRADA.glob("reporte-*")):
        numero, anio, mes = re.match(r"reporte-(\d+)-(\d{4})-(\d{2})", carpeta.name).groups()
        lineas = (carpeta / "pagina-01.txt").read_text(encoding="utf-8").splitlines()
        if not any("Cuadro N° 3" in l for l in lineas):
            errores.append(f"{carpeta.name}: no se encontró el Cuadro N° 3")
            continue
        cuadro = [m.groups() for l in lineas if (m := FILA.match(l))]
        propias = [
            {
                "reporte": int(numero),
                "mes": f"{anio}-{mes}",
                "region": NOMBRES.get(region, region),
                "total": int(total),
                "activos": int(activos),
                "latentes": int(latentes),
            }
            for region, total, activos, latentes in cuadro
        ]
        total = [f for f in propias if f["region"] == "TOTAL"]
        regiones = [f for f in propias if f["region"] != "TOTAL"]
        if len(total) != 1:
            errores.append(f"{carpeta.name}: falta la fila TOTAL")
            continue
        for campo in ("total", "activos", "latentes"):
            suma = sum(f[campo] for f in regiones)
            if suma != total[0][campo]:
                errores.append(f"{carpeta.name}: {campo} suma {suma}, TOTAL dice {total[0][campo]}")
        errores += [
            f"{carpeta.name}: {f['region']} no cuadra activos + latentes"
            for f in propias
            if f["activos"] + f["latentes"] != f["total"]
        ]
        filas += propias

    if errores or not filas:
        sys.exit("\n".join(errores) or "No hay reportes")
    with SALIDA.open("w", encoding="utf-8-sig", newline="") as f:
        escritor = csv.DictWriter(f, filas[0].keys())
        escritor.writeheader()
        escritor.writerows(filas)
    print(f"{SALIDA.relative_to(RAIZ)}: {len(filas)} filas; todas las sumas cuadran")


if __name__ == "__main__":
    main()
