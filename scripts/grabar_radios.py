"""Graba varias radios a la vez desde su señal en vivo.

Uso (desde la carpeta del repositorio):
    .venv\\Scripts\\python.exe scripts\\grabar_radios.py                # 5 minutos
    .venv\\Scripts\\python.exe scripts\\grabar_radios.py --segundos 30  # prueba corta
    .venv\\Scripts\\python.exe scripts\\grabar_radios.py --radios "Radio Milenium" "Radio voz celestial"

Salida: audio/<fecha-hora>_<radio>.wav (16 kHz, mono), listo para Whisper.
Solo admite radios de Amazonas con respondio_30nov = si.
"""

import argparse
import csv
import os
import re
import sys
import time
import unicodedata
import urllib.request
import wave
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import av
import numpy as np

RAIZ = Path(__file__).resolve().parent.parent
CATALOGO = RAIZ / "insumos-clase2" / "radios.csv"
SALIDA = RAIZ / "audio"
FRECUENCIA = 16000
MAXIMO = 8
# Dos radios de provincias distintas.
ELEGIDAS = ["Radio Doble R 96.3", "Radio Calor Bagua Grande"]

# Algunos antivirus definen esta variable y Python falla al abrir conexiones seguras.
os.environ.pop("SSLKEYLOGFILE", None)


class Flujo:
    """Entrega la señal a PyAV a medida que llega, con un plazo máximo."""

    def __init__(self, respuesta, limite):
        self.respuesta, self.limite = respuesta, limite

    def read(self, n):
        if time.monotonic() > self.limite:
            return b""
        return self.respuesta.read1(n)


def nombre_de_archivo(texto):
    simple = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", simple.lower()).strip("-")


def elegir(nombres):
    with CATALOGO.open(encoding="utf-8-sig", newline="") as f:
        disponibles = {
            r["medio"]: r
            for r in csv.DictReader(f)
            if r["departamento"] == "Amazonas" and r["respondio_30nov"] == "si"
        }
    faltan = [n for n in nombres if n not in disponibles]
    if faltan:
        sys.exit(f"No válidas: {', '.join(faltan)}\nDisponibles: {', '.join(disponibles)}")
    return [disponibles[n] for n in dict.fromkeys(nombres)]


def grabar(radio, segundos, marca):
    """Graba una radio; si se corta la señal, vuelve a conectar mientras haya plazo."""
    nombre, url = radio["medio"], radio["stream"]
    destino = SALIDA / f"{marca}_{nombre_de_archivo(nombre)}.wav"
    meta = segundos * FRECUENCIA
    muestras, conexiones, error = 0, 0, ""
    suma_cuadrados = 0.0
    limite = time.monotonic() + segundos + 60

    if not url.lower().startswith(("http://", "https://")):
        return {"radio": nombre, "segundos": 0, "error": "dirección no admitida"}

    with wave.open(str(destino), "wb") as salida:
        salida.setnchannels(1)
        salida.setsampwidth(2)
        salida.setframerate(FRECUENCIA)
        while muestras < meta and time.monotonic() < limite and conexiones < 5:
            conexiones += 1
            try:
                pedido = urllib.request.Request(url, headers={"User-Agent": "grabadora-radio/1.0"})
                with urllib.request.urlopen(pedido, timeout=20) as respuesta:
                    with av.open(Flujo(respuesta, limite), mode="r") as entrada:
                        convertir = av.AudioResampler(format="s16", layout="mono", rate=FRECUENCIA)
                        for trama in entrada.decode(audio=0):
                            for parte in convertir.resample(trama):
                                datos = parte.to_ndarray().reshape(-1)[: meta - muestras]
                                salida.writeframes(datos.tobytes())
                                muestras += len(datos)
                                suma_cuadrados += float(np.sum(datos.astype(np.float64) ** 2))
                            if muestras >= meta:
                                break
            except Exception as e:  # una radio caída no debe detener a las demás
                error = f"{type(e).__name__}: {e}"
                if muestras == 0 and conexiones >= 3:
                    break
                time.sleep(2)

    if muestras == 0:
        destino.unlink(missing_ok=True)
    volumen = (suma_cuadrados / muestras) ** 0.5 / 32768 if muestras else 0.0
    return {
        "radio": nombre,
        "segundos": muestras / FRECUENCIA,
        "conexiones": conexiones,
        "volumen": volumen,
        "archivo": destino if muestras else None,
        "error": error,
    }


def main():
    parser = argparse.ArgumentParser(description="Graba radios de Amazonas a la vez")
    parser.add_argument("--segundos", type=int, default=300)
    parser.add_argument("--radios", nargs="+", default=ELEGIDAS, help="nombres según radios.csv")
    args = parser.parse_args()
    radios = elegir(args.radios)
    if len(radios) > MAXIMO:
        parser.error(f"máximo {MAXIMO} radios")
    if args.segundos < 1:
        parser.error("--segundos debe ser 1 o más")

    SALIDA.mkdir(exist_ok=True)
    marca = datetime.now().strftime("%Y%m%d-%H%M%S")
    print(f"Grabando {len(radios)} radios, {args.segundos} s cada una...", flush=True)
    with ThreadPoolExecutor(len(radios)) as grupo:
        resultados = list(grupo.map(lambda r: grabar(r, args.segundos, marca), radios))

    completas = 0
    for r in resultados:
        if r["segundos"] >= 0.97 * args.segundos:
            estado = "GRABÓ"
            completas += 1
        elif r["segundos"] > 0:
            estado = "INCOMPLETA"
        else:
            estado = "NO GRABÓ"
        print(f"\n{estado}: {r['radio']} ({r['segundos']:.0f} s)")
        if r.get("archivo"):
            print(f"  {r['archivo'].relative_to(RAIZ)}")
            print(f"  conexiones: {r['conexiones']}, volumen medio: {r['volumen']:.3f}")
            if r["volumen"] < 0.002:
                print("  AVISO: el audio está casi en silencio")
        if r["error"]:
            print(f"  último error: {r['error']}")
    print(f"\nCompletas: {completas} de {len(resultados)}")
    sys.exit(0 if completas == len(resultados) else 1)


if __name__ == "__main__":
    main()
